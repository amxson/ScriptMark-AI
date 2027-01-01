"""US-08: line segmentation (OpenCV) + TrOCR handwriting recognition. No text is ever invented."""
import math
import os
import re
import subprocess
import tempfile
import threading
import time
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from .quality import ink_mask

SCRIPT = str(Path(__file__).with_name("winocr.ps1"))

def _weights_on_disk(name: str) -> bool:
    try:
        from huggingface_hub import try_to_load_from_cache
        return any(isinstance(try_to_load_from_cache(name, f), str)
                   for f in ("model.safetensors", "pytorch_model.bin"))
    except Exception:
        return False


# Prefer the larger recogniser when it has been downloaded, otherwise the small one.
TROCR_MODEL = os.environ.get("SCRIPTMARK_OCR_MODEL") or (
    "microsoft/trocr-base-handwritten" if _weights_on_disk("microsoft/trocr-base-handwritten")
    else "microsoft/trocr-small-handwritten")
WINDOWS_MODEL = "Windows.Media.Ocr (built-in)"
BATCH = 4
TIMEOUT = float(os.environ.get("SCRIPTMARK_OCR_TIMEOUT", "180"))  # seconds for one answer
_lock = threading.RLock()
_model = None
COMMON = frozenset("the a an is are was of to in and it that by for on as be with this from or which not can has have "
                   "are used when into each its one two first last".split())


def _trocr_cached() -> bool:
    return os.path.isdir(TROCR_MODEL) or _weights_on_disk(TROCR_MODEL)


def _backend() -> str:
    """"trocr" or "windows". SCRIPTMARK_OCR forces one; otherwise TrOCR only if its weights are on disk."""
    chosen = os.environ.get("SCRIPTMARK_OCR")
    if chosen in ("trocr", "windows"):
        return chosen
    return "trocr" if _trocr_cached() else "windows"


def model_name() -> str:
    return TROCR_MODEL if _backend() == "trocr" else WINDOWS_MODEL


def windows_read(images: list[Image.Image]) -> list[list[str]]:
    """Recognised lines per image, using the OCR engine that ships with Windows (offline)."""
    if not images:
        return []
    with tempfile.TemporaryDirectory() as tmp:
        paths = []
        for i, img in enumerate(images):
            path = os.path.join(tmp, f"{i}.png")
            img.save(path)
            paths.append(path)
        listing = os.path.join(tmp, "list.txt")
        with open(listing, "w", encoding="utf-8") as fh:
            fh.write("\n".join(paths))
        run = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                              "-File", SCRIPT, listing], capture_output=True, timeout=120)
    if run.returncode != 0:
        raise RuntimeError("Windows OCR failed: " + run.stderr.decode("utf-8", "replace")[:500])
    results, current = [], []
    for line in run.stdout.decode("utf-8-sig", "replace").splitlines():
        if line.startswith("LINE\t"):
            current.append(line[5:].strip())
        elif line.strip() == "END":
            results.append(current)
            current = []
    if len(results) != len(images):
        raise RuntimeError("Windows OCR returned an incomplete result.")
    return results


def segment_lines(img: Image.Image) -> list[Image.Image]:
    """Crop the handwritten lines of a region, top to bottom. Blank region -> []."""
    if img.width < 20 or img.height < 10:
        return []
    gray = np.array(img.convert("L"))
    scale = min(2.0, 1600 / gray.shape[1]) if gray.shape[1] > 1600 or gray.shape[1] < 800 else 1.0
    if scale != 1.0:
        gray = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_CUBIC)
    mask = ink_mask(gray)
    rows = (mask > 0).sum(axis=1)
    on = rows > max(2, int(mask.shape[1] * 0.002))
    runs, start = [], None
    for y, v in enumerate(list(on) + [False]):
        if v and start is None:
            start = y
        elif not v and start is not None:
            runs.append([start, y])
            start = None
    if not runs:
        return []
    typical = float(np.median([b - a for a, b in runs if b - a >= 12] or [30]))
    merged = []
    for a, b in runs:
        # join detached dots / descenders to the neighbouring line
        if merged and a - merged[-1][1] < typical * 0.35 and min(b - a, merged[-1][1] - merged[-1][0]) < typical * 0.45:
            merged[-1][1] = b
        else:
            merged.append([a, b])
    crops = []
    for a, b in merged:
        if b - a < max(12, typical * 0.4):
            continue
        band = mask[a:b]
        cols = np.where(band.any(axis=0))[0]
        if len(cols) == 0 or cols[-1] - cols[0] < 12 or (band > 0).sum() < 60:
            continue
        pad = max(4, int((b - a) * 0.15))
        crops.extend(_split_wide(gray, mask, max(0, a - pad), min(gray.shape[0], b + pad),
                                 max(0, cols[0] - pad * 2), min(gray.shape[1], cols[-1] + pad * 2)))
    return crops


def _split_wide(gray, mask, top, bottom, left, right):
    """TrOCR squeezes input to a square, so cut very long lines at a word gap."""
    h, w = bottom - top, right - left
    if w > 12 * h:
        ink = mask[top:bottom, left:right].any(axis=0)
        gaps, start = [], None
        for x, v in enumerate(ink):
            if not v and start is None:
                start = x
            elif v and start is not None:
                if x - start >= h * 0.2 and w * 0.3 < (x + start) / 2 < w * 0.7:
                    gaps.append((start + x) // 2)
                start = None
        if gaps:
            cut = left + min(gaps, key=lambda g: abs(g - w / 2))
            return _split_wide(gray, mask, top, bottom, left, cut) + _split_wide(gray, mask, top, bottom, cut, right)
    return [Image.fromarray(gray[top:bottom, left:right]).convert("RGB")]


def _load():
    global _model
    with _lock:
        if _model is None:
            from transformers import TrOCRProcessor, VisionEncoderDecoderModel
            processor = TrOCRProcessor.from_pretrained(TROCR_MODEL, local_files_only=_trocr_cached())
            _model = processor, VisionEncoderDecoderModel.from_pretrained(TROCR_MODEL, local_files_only=_trocr_cached()).eval()
    return _model


class OcrTimeout(RuntimeError):
    pass


def read_lines(crops: list[Image.Image]) -> list[tuple[str, float]]:
    """(text, confidence) per line. Confidence = geometric mean token probability."""
    if not crops:
        return []
    import torch
    out = []
    deadline = time.monotonic() + TIMEOUT
    with _lock:
        processor, model = _load()
        for i in range(0, len(crops), BATCH):
            if time.monotonic() > deadline:  # checked between groups of lines
                raise OcrTimeout(f"Recognition took longer than {TIMEOUT:g} seconds.")
            pixels = processor(images=crops[i:i + BATCH], return_tensors="pt").pixel_values
            with torch.inference_mode():
                res = model.generate(pixels, num_beams=1, do_sample=False, max_new_tokens=64,
                                     return_dict_in_generate=True, output_scores=True)
            texts = processor.batch_decode(res.sequences, skip_special_tokens=True)
            steps = torch.stack(res.scores, dim=1).log_softmax(-1)
            tokens = res.sequences[:, -steps.shape[1]:]
            chosen = steps.gather(2, tokens.unsqueeze(-1)).squeeze(-1)
            pad = model.generation_config.pad_token_id
            for j, text in enumerate(texts):
                valid = tokens[j] != pad
                mean = chosen[j][valid].mean().item() if valid.any() else -20.0
                out.append((text.strip(), math.exp(mean)))
    return out


def crop_region(img: Image.Image, r: dict) -> Image.Image:
    w, h = img.size
    return img.crop((round(r["x"] * w), round(r["y"] * h), round((r["x"] + r["w"]) * w), round((r["y"] + r["h"]) * h)))


def recognise(images: list[Image.Image]) -> tuple[str, float | None]:
    """OCR several region images in order. Returns ("", None) when there is no handwriting.

    Confidence is None with the Windows engine, which does not report one.
    """
    inked = [(img, crops) for img in images if (crops := segment_lines(img))]
    if not inked:
        return "", None
    if _backend() == "windows":
        lines = [t for page in windows_read([img for img, _ in inked]) for t in page]
        return "\n".join(t for t in lines if any(c.isalnum() for c in t)), None
    lines = [(t, c) for t, c in read_lines([c for _, crops in inked for c in crops]) if any(ch.isalnum() for ch in t)]
    if not lines:
        return "", None
    lines = [(re.sub(r"\s+([.,;:!?])", r"\1", t), c) for t, c in lines]  # tokeniser spacing, not handwriting
    weight = sum(len(t) for t, _ in lines)
    return "\n".join(t for t, _ in lines), round(sum(c * len(t) for t, c in lines) / weight, 4)


def _common_words(lines: list[str]) -> int:
    return sum(w in COMMON for w in re.findall(r"[a-z]+", " ".join(lines).lower()))


def looks_upside_down(img: Image.Image) -> bool:
    """Is the page clearly more readable after turning it 180 degrees?"""
    crops = sorted(segment_lines(img), key=lambda c: c.width, reverse=True)[:2]
    if not crops:
        return False
    if _backend() == "windows":
        upright, flipped = (_common_words(lines) for lines in windows_read([img, img.rotate(180)]))
        return flipped >= upright + 2
    res = read_lines(crops + [c.rotate(180) for c in crops])
    n = len(crops)
    upright = sum(c for _, c in res[:n]) / n
    flipped = sum(c for _, c in res[n:]) / n
    return flipped > upright + 0.12
