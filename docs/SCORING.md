# How scoring works and how well

## Method

For each rubric criterion, a natural language inference model (`cross-encoder/nli-deberta-v3-base`) asks whether any sentence of the answer, read together with the question, **entails** the criterion. If the probability is at least 0.05 the criterion's marks are awarded. The mark is the sum of awarded weights. Without that model the app falls back to sentence similarity (MiniLM) and says which method produced each score.

## Why it changed

The similarity baseline gave correct paraphrases zero: it compares topic and wording, not whether a statement is made. Its negation checks were hand-written rules that missed most contradictions.

## Evaluation

- Development set: `evaluation/scoring_cases.py` (27 answers, 77 rubric verdicts). All choices, including the model and the threshold, were made here.
- Test set: `evaluation/scoring_test.py` (30 answers, 72 verdicts, five new questions), written and labelled before this round and scored once.
- Candidates and development results: run `evaluation/experiment.py`.

| Test set | MAE (marks per answer) | Verdicts correct | Marks wrongly awarded |
|---|---|---|---|
| Never award anything | 2.23 | 43/72 | 0 |
| Similarity baseline | 1.90 | 48/72 | 10 |
| Entailment (adopted) | **1.00** | **59/72** | **7** |

MAE by answer type, baseline then adopted: correct 0.60 → 0.40; paraphrase 4.80 → 1.80; partial 1.00 → 0.60; irrelevant 0.00 → 0.00; contradictory 2.20 → 0.00; keyword stuffing 2.80 → **3.20 (worse)**.

## Limits, to say out loud

- The questions, answers and "human" marks were written by the development assistant, not by instructors. This is indicative, not a benchmark. The next step is instructors marking real answers.
- **Keyword lists fool it.** All 7 wrong awards on the test set are from stuffed answers. The app warns when text looks like a keyword list but does not change the mark.
- It still errs outside the test set: in the demo, a wrong answer ("a primary key can be repeated... can be null") receives 3/10.
- A threshold of 0.05 is very low. It was the best on development data, and it should be re-chosen on a larger, instructor-marked set.
- Every mark is provisional.
