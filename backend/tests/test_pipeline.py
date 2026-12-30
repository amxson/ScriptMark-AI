import io
import os
from types import SimpleNamespace as NS

import pytest
from PIL import Image, ImageDraw, ImageFont

from app.pipeline import ocr, quality, scoring

FONT = "C:/Windows/Fonts/segoepr.ttf"
LINES = ["Photosynthesis is the process by which plants", "make glucose using light energy from the sun.",
         "Oxygen is released as a by product."]


def page(lines=LINES):
    img = Image.new("RGB", (1600, 1000), "white")
    draw, font = ImageDraw.Draw(img), ImageFont.truetype(FONT, 48)
    for i, text in enumerate(lines):
        draw.text((90, 80 + i * 150), text, font=font, fill=(25, 25, 60))
        draw.line((0, 180 + i * 150, 1600, 180 + i * 150), fill=(170, 190, 220), width=2)
    return img


def png(img):
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def codes(img):
    return [w["code"] for w in quality.check_page(img)[0]]


def question(criteria, model="Plants make glucose using light energy. Oxygen is released."):
    return NS(prompt="Explain", max_mark=sum(w for _, w in criteria), model_answer=model,
              criteria=[NS(description=d, weight=w) for d, w in criteria])


def test_clean_page_has_no_warnings():
    assert codes(page()) == []


def test_quality_warnings():
    from PIL import ImageEnhance, ImageFilter
    assert "blank" in codes(Image.new("RGB", (1000, 1400), "white"))
    assert "dark" in codes(ImageEnhance.Brightness(page()).enhance(0.3))
    assert "blur" in codes(page().filter(ImageFilter.GaussianBlur(5)))
    assert "rotated" in codes(page().rotate(90, expand=True))


def test_small_skew_is_corrected():
    warnings, metrics, _ = quality.check_page(page().rotate(3, fillcolor="white"))
    assert not warnings and -4 <= metrics["skew"] <= -2


def test_load_pages_checks_content():
    assert len(quality.load_pages(png(page()))) == 1
    pdf = io.BytesIO()
    page().save(pdf, "PDF", save_all=True, append_images=[page()])
    assert len(quality.load_pages(pdf.getvalue())) == 2
    for bad in (b"", b"hello.pdf", b"%PDF-broken"):
        with pytest.raises(quality.BadFile):
            quality.load_pages(bad)


def test_segmentation_and_blank_never_invents_text(monkeypatch):
    assert len(ocr.segment_lines(page())) in range(3, 7)  # long lines are cut at word gaps
    blank = Image.new("RGB", (1000, 800), "white")
    ImageDraw.Draw(blank).line((0, 400, 1000, 400), fill=(170, 190, 220), width=2)
    monkeypatch.setattr(ocr, "windows_read", lambda *_: pytest.fail("OCR ran on a blank region"))
    monkeypatch.setattr(ocr, "read_lines", lambda *_: pytest.fail("OCR ran on a blank region"))
    assert ocr.recognise([blank]) == ("", None)


@pytest.fixture
def lexical(monkeypatch):
    monkeypatch.setenv("SCRIPTMARK_SCORER", "lexical")


def test_scoring(lexical):
    q = question([("Mentions that plants make glucose using light energy", 2), ("Oxygen is released", 1)])
    good = scoring.score_answer(q, "Plants make glucose using light energy. Oxygen is released.")
    assert good["score"] == 3 and all(e["status"] == "met" for e in good["evidence"])
    assert scoring.score_answer(q, "A stack is last in first out.")["score"] == 0
    negated = scoring.score_answer(q, "Oxygen is not released.")
    assert negated["evidence"][1]["status"] == "unclear" and negated["score"] == 0


def test_failures_are_not_zero(lexical):
    q = question([("Oxygen is released", 1)])
    assert scoring.score_answer(q, "")["score_status"] == "no_text"
    q.max_mark = 5
    result = scoring.score_answer(q, "Oxygen is released")
    assert result["score_status"] == "unavailable" and result["score"] is None


def test_model_failure_is_unavailable(monkeypatch):
    monkeypatch.setenv("SCRIPTMARK_SCORER", "minilm")
    monkeypatch.setattr(scoring, "embed", lambda _: (_ for _ in ()).throw(RuntimeError("boom")))
    result = scoring.score_answer(question([("Oxygen is released", 1)]), "Oxygen is released")
    assert result["score_status"] == "unavailable" and result["score"] is None


@pytest.mark.skipif(os.name != "nt" or os.environ.get("SKIP_REAL_OCR") == "1", reason="needs Windows OCR")
def test_real_ocr(monkeypatch):
    monkeypatch.setenv("SCRIPTMARK_OCR", "windows")
    text, _ = ocr.recognise([page()])
    assert "glucose" in text.lower() and "oxygen" in text.lower()
