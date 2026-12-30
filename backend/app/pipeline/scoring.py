"""US-09: provisional rubric scoring by sentence similarity. A baseline, not a marker."""
import difflib
import hashlib
import json
import os
import re
import threading

import numpy as np

MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
THRESHOLD = 0.6       # similarity needed to award a criterion
BORDERLINE = 0.45      # between the two: "unclear", not awarded
KEYWORD_MATCH = 0.8    # MiniLM also accepts near-complete keyword agreement (robust to OCR slips)
OPPOSITES = [({"unique", "uniquely", "distinct"}, {"repeated", "repeat", "repeats", "duplicate", "duplicated", "duplicates"}),
             ({"increase", "increases", "increased"}, {"decrease", "decreases", "decreased"})]
LEXICAL_NAME = "lexical-overlap fallback (not semantic)"
LEXICAL_THRESHOLD, LEXICAL_BORDERLINE = 0.6, 0.4
STOPWORDS = frozenset("a an the is are was were be been being of to in on at and or it its this that these those by for "
                      "as with from which who when then than into their they them there can will would may does do did "
                      "has have had not no never cannot without also very so but".split())
QUESTION_WORDS = frozenset("what explain describe define how why give state main properties".split())
_lock = threading.RLock()
_model = None
_nli = None
NLI_NAME = "cross-encoder/nli-deberta-v3-base"
ENTAIL_MIN = 0.05      # chosen on development answers only


def nli_enabled() -> bool:
    if os.environ.get("SCRIPTMARK_NLI") == "0":
        return False
    try:
        from huggingface_hub import try_to_load_from_cache
        return any(isinstance(try_to_load_from_cache(NLI_NAME, f), str)
                   for f in ("model.safetensors", "pytorch_model.bin"))
    except Exception:
        return False

NEGATION = re.compile(r"\b(not|no|never|without|cannot|neither|nor|none|isn|aren|doesn|don|didn|won|wasn|weren|can)(?:\s*['’]\s*t)\b"
                      r"|\b(not|no|never|without|cannot|neither|nor|none)\b", re.I)
NUMBER_WORDS = {w: str(i) for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve".split())}
INSTRUCTION = re.compile(r"^\s*(?:(?:the )?(?:student|answer)\s+)?(?:correctly\s+)?"
                         r"(?:mention|state|explain|identif(?:y|ie)|describe|name|give|define|note|say)(?:s|es)?\s+(?:that\s+)?", re.I)


def embed(texts: list[str]):
    """Unit-length embeddings."""
    global _model
    with _lock:
        if _model is None:
            from sentence_transformers import SentenceTransformer
            _model = SentenceTransformer(MODEL_NAME, device="cpu", local_files_only=True)
        return _model.encode(texts, normalize_embeddings=True)


def backend() -> str:
    """"minilm" or "lexical". SCRIPTMARK_SCORER forces one; MiniLM is used only if its weights are on disk."""
    chosen = os.environ.get("SCRIPTMARK_SCORER")
    if chosen in ("minilm", "lexical"):
        return chosen
    try:
        from huggingface_hub import try_to_load_from_cache
        cached = any(isinstance(try_to_load_from_cache(MODEL_NAME, f), str)
                     for f in ("model.safetensors", "pytorch_model.bin"))
    except Exception:
        cached = False
    return "minilm" if cached else "lexical"


def model_name() -> str:
    if backend() != "minilm":
        return LEXICAL_NAME
    return NLI_NAME if nli_enabled() else MODEL_NAME


def _terms(text: str) -> list[str]:
    out = []
    for w in re.findall(r"[a-z0-9]+", text.lower()):
        if w in STOPWORDS:
            continue
        w = NUMBER_WORDS.get(w, w)
        for suffix in ("ing", "ed", "es", "s"):
            if w.endswith(suffix) and len(w) - len(suffix) >= 3:
                w = w[:-len(suffix)]
                break
        out.append(w[:7])
    return out


def lexical_similarity(sentences: list[str], references: list[str]) -> np.ndarray:
    """[i, j] = share of reference j's content words found in sentence i (tolerates small OCR slips)."""
    rows = [set(_terms(s)) for s in sentences]
    cols = [set(_terms(r)) for r in references]
    out = np.zeros((len(rows), len(cols)))
    for i, have in enumerate(rows):
        for j, want in enumerate(cols):
            if want:
                out[i, j] = sum(bool(difflib.get_close_matches(t, have, 1, 0.8)) for t in want) / len(want)
    return out


def clauses(text: str) -> list[str]:
    """Sentences and clauses. OCR line breaks are wraps, not sentence ends."""
    flat = re.sub(r"\s+", " ", text.replace("\n", " ")).strip()
    flat = re.sub(r"(?<=[a-z])\+|\+(?=[a-z])", "t", flat)  # recognisers often read a handwritten t as +
    flat = re.sub(r"\s\.(?=\s+[a-z]|$)", "", flat)  # stray " ." the recogniser adds at line ends
    sentences = [s.strip(" .") for s in re.split(r"(?<=[.!?;])\s+", flat) if len(s.strip(" .")) > 2]
    parts = list(sentences)
    for s in sentences:
        sub = [p.strip() for p in re.split(r",\s+|\s+(?:and|but|because|whereas|while|so)\s+", s) if len(p.split()) >= 4]
        parts += sub if len(sub) > 1 else []
    return list(dict.fromkeys(parts))


def _negated(s: str) -> bool:
    return len(NEGATION.findall(s)) % 2 == 1


def _numbers(s: str) -> set[str]:
    return {NUMBER_WORDS.get(t, t) for t in re.findall(r"\d+(?:\.\d+)?|[a-z]+", s.lower())
            if t[0].isdigit() or (t in NUMBER_WORDS and t != "one")}


def demote(texts: list[str], prompt: str) -> list[str]:
    """Drop the question's own words before embedding ("question demoting"). Every answer repeats them, so they
    make unrelated statements about the same topic look alike."""
    topic = set(re.findall(r"[a-z]+", prompt.lower())) - STOPWORDS - QUESTION_WORDS
    topic |= {w + "s" for w in topic}
    out = []
    for t in texts:
        kept = " ".join(w for w in t.split() if re.sub(r"[^a-z]", "", w.lower()) not in topic)
        out.append(kept if len(kept.split()) >= 2 else t)
    return out


def with_context(sentences: list[str]) -> dict[str, str]:
    """"It ..." loses its subject on its own: also compare "previous. It ...". Maps that pair to the new part,
    which is what the negation/number checks must look at."""
    flat = [s for s in sentences]
    return {f"{a}. {b}": b for a, b in zip(flat, flat[1:])
            if re.match(r"(it|its|they|their|this|these)\b", b, re.I) and b not in a and a not in b}


def _opposed(sentence: str, reference: str) -> bool:
    s, r = (set(re.findall(r"[a-z]+", t.lower())) for t in (sentence, reference))
    return any((s & a and r & b) or (s & b and r & a) for a, b in OPPOSITES)


def _sha(value) -> str:
    return hashlib.sha256(json.dumps(value).encode()).hexdigest()


def text_hash(text: str) -> str:
    return _sha(text or "")


def setup_hash(question) -> str:
    return _sha([question.prompt, question.max_mark, question.model_answer,
                 [[c.description, c.weight] for c in question.criteria]])


def inputs_hash(question, text: str) -> str:
    payload = [question.prompt, question.max_mark, question.model_answer,
               [[c.description, c.weight] for c in question.criteria], text, model_name(), THRESHOLD, ENTAIL_MIN]
    return hashlib.sha256(json.dumps(payload).encode()).hexdigest()


def similarity_evidence(question, text: str) -> list[dict]:
    """Per-criterion evidence from the similarity baseline alone (used by the method comparison)."""
    return score_answer(question, text, entailment=None)["evidence"]


def nli(pairs: list[tuple[str, str]]) -> np.ndarray:
    """[contradiction, entailment, neutral] probabilities for (premise, hypothesis) pairs."""
    global _nli
    with _lock:
        if _nli is None:
            from sentence_transformers import CrossEncoder
            _nli = CrossEncoder(NLI_NAME, device="cpu")
        return np.asarray(_nli.predict(pairs, apply_softmax=True))


def entailment_evidence(question, sents: list[str], similarity: list[dict]) -> list[dict]:
    """Award a criterion when some sentence of the answer entails it (NLI). Chosen and measured in
    evaluation/experiment.py, so keep premise, hypothesis and threshold exactly as evaluated there."""
    out = []
    for item, criterion in zip(similarity, question.criteria):
        probs = nli([(f"{question.prompt} {sentence}", criterion.description) for sentence in sents])
        best = int(probs[:, 1].argmax())
        entail, contra = float(probs[best, 1]), float(probs[best, 0])
        if entail >= ENTAIL_MIN:
            status, note = "met", "The answer appears to state this criterion."
        elif similarity_borderline(item):
            status, note = "unclear", "Related wording, but the answer does not clearly state this. Please check."
        elif contra >= 0.9:
            status, note = "not_met", "The answer appears to say something different."
        else:
            status, note = "not_met", "Nothing in the answer states this criterion."
        out.append({"criterion": criterion.description, "weight": criterion.weight,
                    "awarded": criterion.weight if status == "met" else 0, "status": status,
                    "similarity": None, "entailment": round(entail, 3), "sentence": sents[best], "note": note})
    return out


def similarity_borderline(item: dict) -> bool:
    return (item["similarity"] or 0) >= BORDERLINE


def looks_like_keyword_list(text: str) -> bool:
    """Many words but almost no grammar words: the known way to fool both scoring methods."""
    words = re.findall(r"[a-z]+", text.lower())
    return len(words) >= 6 and sum(w in STOPWORDS for w in words) / len(words) < 0.2


def score_answer(question, text: str, entailment="auto") -> dict:
    """Return {score_status, score, evidence, score_message}. Never a zero for a failure."""
    def none(status, message):
        return {"score_status": status, "score": None, "evidence": [], "score_message": message}

    from ..exams import question_problems
    if not (text or "").strip():
        return none("no_text", "No handwriting was recognised, so no score is suggested.")
    problems = question_problems(question)
    if problems:
        return none("unavailable", "Question is incomplete: " + " ".join(problems))
    sents = clauses(text)
    context = with_context(sents)
    sents = sents + list(context)
    if not sents:
        return none("unavailable", "The recognised text is too short to assess.")
    criteria = [INSTRUCTION.sub("", c.description).strip() or c.description for c in question.criteria]
    model_sents = clauses(question.model_answer)
    scorer = backend()
    threshold, borderline = (THRESHOLD, BORDERLINE) if scorer == "minilm" else (LEXICAL_THRESHOLD, LEXICAL_BORDERLINE)
    try:
        if scorer == "minilm":
            vectors = embed(demote(sents + criteria + model_sents, question.prompt))
            s_vec, rest = vectors[:len(sents)], vectors[len(sents):]
            c_vec, m_vec = rest[:len(criteria)], rest[len(criteria):]
            direct_all = s_vec @ c_vec.T
            support_all = m_vec @ c_vec.T          # model sentence vs criterion
            via_all = s_vec @ m_vec.T              # answer sentence vs model sentence
            keywords = lexical_similarity(sents, criteria)
        else:
            direct_all = lexical_similarity(sents, criteria)
            support_all = lexical_similarity(model_sents, criteria)
            via_all = lexical_similarity(sents, model_sents)
    except Exception:
        return none("unavailable", "The scoring model could not be run. Try rescoring later.")

    evidence, total = [], 0.0
    for i, criterion in enumerate(question.criteria):
        sims, reference = direct_all[:, i].copy(), [criteria[i]] * len(sents)
        if model_sents:
            j = int(support_all[:, i].argmax())
            if support_all[j, i] >= borderline:  # a model-answer sentence that expresses this criterion
                for k in range(len(sents)):
                    if via_all[k, j] > sims[k]:
                        sims[k], reference[k] = via_all[k, j], model_sents[j]
        # among near-equal matches take the shortest, so a neighbouring clause cannot trigger the checks below
        best = min(np.flatnonzero(sims >= sims.max() - 0.01), key=lambda k: len(sents[k]))
        sim, sentence, ref = float(sims[best]), sents[best], reference[best]
        status, note = "not_met", "No sentence is close enough to this criterion."
        by_keywords = False
        if scorer == "minilm" and sim < threshold and keywords[:, i].max() >= KEYWORD_MATCH:
            k = int(keywords[:, i].argmax())
            sentence, ref, by_keywords = sents[k], criteria[i], True
        if sim >= threshold or by_keywords:
            status, note = "met", "Closest sentence in the answer supports this criterion."
            if by_keywords:
                note = "Matched on key words (meaning similarity was low). Please check."
            checked = context.get(sentence, sentence)
            if _opposed(checked, ref):
                status, note = "unclear", "Possible contradiction (opposite wording). Please check."
            elif _negated(checked) != _negated(ref):
                status, note = "unclear", "Possible contradiction (negation differs). Please check."
            elif _numbers(ref) and _numbers(checked) and not _numbers(ref) & _numbers(checked):
                status, note = "unclear", "Numbers differ from the expected answer. Please check."
        elif sim >= borderline:
            status, note = "unclear", "Borderline similarity, not awarded. Please check."
        awarded = status == "met"
        total += criterion.weight if awarded else 0
        evidence.append({"criterion": criterion.description, "weight": criterion.weight,
                         "awarded": criterion.weight if awarded else 0, "status": status,
                         "similarity": round(sim, 3), "sentence": sentence, "note": note})
    message = "Provisional AI recommendation. Instructor review required." if scorer == "minilm" else \
        "Provisional estimate from keyword overlap only (semantic model not installed). " \
        "Paraphrases may be missed. Instructor review required."
    if entailment == "auto" and scorer == "minilm" and nli_enabled():
        try:
            evidence = entailment_evidence(question, sents, evidence)
        except Exception:
            return none("unavailable", "The scoring model could not be run. Try rescoring later.")
        total = sum(e["awarded"] for e in evidence)
    if looks_like_keyword_list(text):
        message = "Warning: this reads like a list of keywords, which the model often over-rewards. " \
                  "Check every mark."
    return {"score_status": "ready", "score": round(min(max(total, 0.0), question.max_mark), 2),
            "evidence": evidence, "score_message": message}
