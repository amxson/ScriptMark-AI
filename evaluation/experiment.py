"""Round 2: can anything beat the similarity baseline? Measured by marks MAE and wrong awards.

Development data (DEV + HELD_OUT in scoring_cases.py) chooses every setting, using leave-one-question-out
where something is fitted. scoring_test.py is then scored once. Features are cached in features.json.
"""
import json
import sys
from pathlib import Path
from types import SimpleNamespace as N

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "backend"), str(HERE)]

from app.pipeline import scoring
from scoring_cases import DEV, HELD_OUT, QUESTIONS
from scoring_test import QUESTIONS as TEST_QUESTIONS, TEST

ALL_QUESTIONS = QUESTIONS | TEST_QUESTIONS
NLI = ["cross-encoder/nli-deberta-v3-small", "cross-encoder/nli-deberta-v3-base"]
EMB = ["sentence-transformers/all-MiniLM-L6-v2", "sentence-transformers/all-mpnet-base-v2"]


def question(key):
    prompt, max_mark, model, criteria = ALL_QUESTIONS[key]
    return N(prompt=prompt, max_mark=max_mark, model_answer=model,
             criteria=[N(description=d, weight=w) for d, w in criteria])


def features():
    from sentence_transformers import CrossEncoder, SentenceTransformer
    cases = [("dev", k, a, w) for k, a, w in DEV + HELD_OUT] + [("test", k, a, w) for k, a, w, _ in TEST]
    rows = []
    for split, key, answer, want in cases:
        q = question(key)
        sents = scoring.clauses(answer)
        sents += list(scoring.with_context(sents))
        base = scoring.score_answer(q, answer, entailment=None)["evidence"]
        for c, criterion in enumerate(q.criteria):
            rows.append({"split": split, "q": key, "answer": answer, "weight": criterion.weight,
                         "max": q.max_mark, "want": int(want[c]), "hyp": criterion.description,
                         "prompt": q.prompt, "sents": sents, "baseline": int(base[c]["status"] == "met"),
                         "keyword": float(scoring.lexical_similarity(sents, [criterion.description]).max()),
                         "negation": int(all(scoring._negated(s) != scoring._negated(criterion.description) for s in sents))})
    for name in EMB:
        model, tag = SentenceTransformer(name, device="cpu"), name.split("/")[-1]
        for r in rows:
            for label, texts in (("raw", r["sents"] + [r["hyp"]]),
                                 ("demoted", scoring.demote(r["sents"] + [r["hyp"]], r["prompt"]))):
                v = model.encode(texts, normalize_embeddings=True)
                r[f"{tag}:{label}"] = float((v[:-1] @ v[-1]).max())
        print("done", tag, flush=True)
    for name in NLI:
        model, tag = CrossEncoder(name, device="cpu"), name.split("-")[-1]
        labels = {v.lower(): int(k) for k, v in model.model.config.id2label.items()}
        for r in rows:
            p = model.predict([(f"{r['prompt']} {s}", r["hyp"]) for s in r["sents"]], apply_softmax=True)
            entail, contra = p[:, labels["entailment"]], p[:, labels["contradiction"]]
            r[f"{tag}:entail"] = float(entail.max())
            r[f"{tag}:contra"] = float(contra.max())
            r[f"{tag}:net"] = float((entail - contra).max())
        print("done nli", tag, flush=True)
    return rows


def marks(rows, predicted):
    """MAE in marks per answer, MAE as a share of the maximum, correct verdicts, wrong awards."""
    answers = {}
    for r, p in zip(rows, predicted):
        a = answers.setdefault((r["q"], r["answer"]), [0.0, 0.0, r["max"]])
        a[0] += r["weight"] * p
        a[1] += r["weight"] * r["want"]
    errors = [abs(got - want) for got, want, _ in answers.values()]
    share = [abs(got - want) / top for got, want, top in answers.values()]
    correct = sum(int(p) == r["want"] for r, p in zip(rows, predicted))
    wrong = sum(bool(p) and not r["want"] for r, p in zip(rows, predicted))
    return float(np.mean(errors)), float(np.mean(share)), correct, wrong


def show(label, rows, predicted):
    mae, share, correct, wrong = marks(rows, predicted)
    print(f"{label:34} MAE {mae:.2f} marks ({share:.0%} of max)  correct {correct}/{len(rows)}  wrong awards {wrong}")


def threshold_method(name, dev):
    best = max(np.arange(0.05, 0.96, 0.025),
               key=lambda t: (-marks(dev, [r[name] >= t for r in dev])[1], -marks(dev, [r[name] >= t for r in dev])[3]))
    return lambda rows: [r[name] >= best for r in rows], round(float(best), 3)


def logistic(names, dev, c, cut):
    from sklearn.linear_model import LogisticRegression

    def fit(train):
        m = LogisticRegression(C=c, max_iter=2000).fit([[r[n] for n in names] for r in train], [r["want"] for r in train])
        return lambda rows: m.predict_proba([[r[n] for n in names] for r in rows])[:, 1] >= cut, m

    cross = np.zeros(len(dev), bool)
    for key in {r["q"] for r in dev}:
        held = [i for i, r in enumerate(dev) if r["q"] == key]
        predict, _ = fit([r for r in dev if r["q"] != key])
        cross[held] = predict([dev[i] for i in held])
    return cross, fit(dev)


def main():
    cache = HERE / "features.json"
    if cache.exists():
        rows = json.loads(cache.read_text(encoding="utf-8"))
    else:
        rows = features()
        cache.write_text(json.dumps(rows), encoding="utf-8")
    dev = [r for r in rows if r["split"] == "dev"]
    test = [r for r in rows if r["split"] == "test"]

    print("DEVELOPMENT")
    show("never award", dev, [0] * len(dev))
    show("current baseline", dev, [r["baseline"] for r in dev])
    candidates = {}
    for name in ("all-mpnet-base-v2:demoted", "all-mpnet-base-v2:raw", "small:net", "base:entail", "base:net"):
        predict, t = threshold_method(name, dev)
        show(f"{name} >= {t}", dev, predict(dev))
        candidates[f"{name} >= {t}"] = (marks(dev, predict(dev)), predict)
    mini = ["all-MiniLM-L6-v2:demoted", "all-MiniLM-L6-v2:raw", "keyword", "negation"]
    sets = {"minilm+nli-small": mini + ["small:entail", "small:contra"],
            "minilm+nli-base": mini + ["base:entail", "base:contra"],
            "mpnet+nli-base": ["all-mpnet-base-v2:demoted", "all-mpnet-base-v2:raw", "keyword", "negation",
                               "base:entail", "base:contra"],
            "minilm only": mini}
    for label, names in sets.items():
        options = []
        for c in (0.3, 1, 3, 10):
            for cut in (0.4, 0.5, 0.6, 0.7):
                cross, (predict, model) = logistic(names, dev, c, cut)
                m = marks(dev, cross)
                options.append(((m[1], m[3]), c, cut, cross, predict, model))
        _, c, cut, cross, predict, model = min(options, key=lambda o: o[0])
        title = f"fitted {label} C={c} cut={cut}"
        show(title + " (cross-val)", dev, cross)
        candidates[title] = (marks(dev, cross), predict)
        print("      weights", dict(zip(names, np.round(model.coef_[0], 2).tolist())), "bias", round(float(model.intercept_[0]), 2))

    chosen = min(candidates, key=lambda k: (candidates[k][0][1], candidates[k][0][3]))
    print("\nCHOSEN on development:", chosen)
    print("\nFRESH TEST (scored once)")
    show("never award", test, [0] * len(test))
    show("current baseline", test, [r["baseline"] for r in test])
    show("chosen method", test, candidates[chosen][1](test))
    kinds = {text: kind for _, text, _, kind in TEST}
    for kind in ("correct", "paraphrase", "partial", "irrelevant", "stuffing", "contradictory"):
        part = [r for r in test if kinds[r["answer"]] == kind]
        a, b = marks(part, [r["baseline"] for r in part]), marks(part, candidates[chosen][1](part))
        print(f"  {kind:14} baseline MAE {a[0]:.2f} wrong {a[3]:<2} | chosen MAE {b[0]:.2f} wrong {b[3]}")


if __name__ == "__main__":
    main()
