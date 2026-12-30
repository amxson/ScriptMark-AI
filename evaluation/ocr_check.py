"""Character and word error rate of the recogniser on the synthetic samples.

Font-rendered pages only: this checks the pipeline, it does not measure accuracy on real handwriting.
Usage: python evaluation/ocr_check.py [model name]
"""
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "samples")]
if len(sys.argv) > 1:
    os.environ["SCRIPTMARK_OCR_MODEL"] = sys.argv[1]

from PIL import Image

from app.pipeline import ocr
from make_samples import GOOD, PARTIAL, WRONG


def distance(a, b):
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        prev, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            prev, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, prev + (x != y))
    return row[-1]


def main():
    print("model:", ocr.model_name())
    cases = [("student-001_q1.png", GOOD), ("student-002_q1.jpg", PARTIAL), ("student-003_q1.png", WRONG)]
    for name, truth in cases:
        start = time.time()
        text, confidence = ocr.recognise([Image.open(ROOT / "samples" / "papers" / name).convert("RGB")])
        want, got = " ".join(truth), " ".join(text.split())
        cer = distance(want, got) / len(want)
        wer = distance(want.split(), got.split()) / len(want.split())
        print(f"{name}: CER {cer:.1%} WER {wer:.1%} confidence {confidence} time {time.time() - start:.1f}s\n  {got}")


if __name__ == "__main__":
    main()
