"""US-06/07: file decoding and page quality checks. Works on derived page images only."""
import io
import threading

import cv2
import numpy as np
import pypdfium2 as pdfium
from PIL import Image, ImageOps

MAX_FILE_BYTES = 20 * 1024 * 1024
MAX_PDF_PAGES = 25
MAX_PIXELS = 40_000_000
MAX_SIDE = 2500

BLUR_MIN = 120.0      # variance of Laplacian at 1200 px width
DARK_MAX = 120.0      # mean grey level
BLANK_INK = 0.0008    # fraction of ink pixels


_PDF_LOCK = threading.Lock()  # pdfium is not thread-safe and uploads run in a thread pool


class BadFile(ValueError):
    pass


def sniff(data: bytes) -> str | None:
    if data[:5] == b"%PDF-":
        return "pdf"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if data[:3] == b"\xff\xd8\xff":
        return "jpg"
    return None


def _fit(img: Image.Image) -> Image.Image:
    img = img.convert("RGB")
    img.thumbnail((MAX_SIDE, MAX_SIDE))
    return img


def _render_pdf(data: bytes) -> list[Image.Image]:
    doc = pdfium.PdfDocument(data)
    try:
        if not 1 <= len(doc) <= MAX_PDF_PAGES:
            raise BadFile(f"A PDF must have 1 to {MAX_PDF_PAGES} pages.")
        pages = []
        for i in range(len(doc)):
            page = doc[i]
            w, h = page.get_size()
            pages.append(_fit(page.render(scale=min(200 / 72, MAX_SIDE / max(w, h))).to_pil()))
        return pages
    finally:
        doc.close()


def load_pages(data: bytes) -> list[Image.Image]:
    """Decode an upload into page images, raising BadFile with a plain reason."""
    kind = sniff(data)
    if not data:
        raise BadFile("The file is empty.")
    if kind is None:
        raise BadFile("Not a PDF, JPG or PNG file.")
    if len(data) > MAX_FILE_BYTES:
        raise BadFile("The file is larger than 20 MB.")
    try:
        if kind == "pdf":
            with _PDF_LOCK:
                return _render_pdf(data)
        img = Image.open(io.BytesIO(data))
        if img.width * img.height > MAX_PIXELS:
            raise BadFile("The image has too many pixels (limit 40 megapixels).")
        img = ImageOps.exif_transpose(img)
        if img.mode in ("RGBA", "LA", "P"):
            img = img.convert("RGBA")
            img = Image.alpha_composite(Image.new("RGBA", img.size, "white"), img)
        return [_fit(img)]
    except BadFile:
        raise
    except Exception as exc:
        raise BadFile("The file is damaged or cannot be read.") from exc


def ink_mask(gray: np.ndarray) -> np.ndarray:
    """Ink = 255. Flattens uneven lighting, then removes ruled and margin lines."""
    k = max(15, gray.shape[1] // 40) | 1
    background = cv2.medianBlur(cv2.dilate(gray, np.ones((7, 7), np.uint8)), min(k, 51))
    flat = cv2.divide(gray, background, scale=255)
    otsu, _ = cv2.threshold(flat, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    mask = ((flat < min(otsu, 210)) * 255).astype(np.uint8)  # cap: paper noise is never ink
    h, w = mask.shape
    lines = cv2.morphologyEx(mask, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (max(40, w // 8), 1)))
    lines |= cv2.morphologyEx(mask, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, max(40, h // 8))))
    mask[cv2.dilate(lines, np.ones((3, 3), np.uint8)) > 0] = 0
    # drop specks
    n, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    keep = stats[:, cv2.CC_STAT_AREA] >= 8
    keep[0] = False
    return (keep[labels] * 255).astype(np.uint8)


def _profile_score(mask: np.ndarray) -> float:
    p = mask.sum(axis=1).astype(float) / 255
    return float(np.sum(np.diff(p) ** 2))


def _best_angle(mask: np.ndarray) -> tuple[float, float]:
    """(rotation in degrees that makes text lines most horizontal, sharpness of the line profile)."""
    side = max(mask.shape)
    square = np.zeros((side, side), np.uint8)  # same canvas for both reading directions
    top, left = (side - mask.shape[0]) // 2, (side - mask.shape[1]) // 2
    square[top:top + mask.shape[0], left:left + mask.shape[1]] = mask
    small = cv2.resize(square, (800, 800), interpolation=cv2.INTER_AREA)

    def score(a):
        m = cv2.getRotationMatrix2D((400, 400), a, 1)
        return _profile_score(cv2.warpAffine(small, m, (800, 800)))

    best = max(np.arange(-12, 12.5, 1.0), key=score)
    fine = max(np.arange(best - 0.75, best + 1, 0.25), key=score)
    return float(fine), score(fine)


def skew_angle(mask: np.ndarray) -> float:
    return _best_angle(mask)[0]


def rotate(img: Image.Image, angle: float) -> Image.Image:
    return img.rotate(angle, resample=Image.BICUBIC, expand=False, fillcolor=(255, 255, 255))


def is_sideways(mask: np.ndarray) -> bool:
    return _best_angle(mask.T)[1] > max(_best_angle(mask)[1], 1.0) * 1.6


def clean(img: Image.Image) -> Image.Image:
    """The page as the recogniser reads it: grayscale, lightly denoised, contrast normalised (Figure 4.7)."""
    gray = cv2.medianBlur(np.array(img.convert("L")), 3)
    low, high = np.percentile(gray, (0.5, 99))
    return Image.fromarray(np.clip((gray - low) * 255.0 / max(1, high - low), 0, 255).astype(np.uint8)).convert("RGB")


def check_page(img: Image.Image, upside_down=None):
    """Return (warnings, metrics, image). The image is deskewed when the angle is small.

    upside_down: optional callable(image) -> bool.
    """
    gray = np.array(img.convert("L"))
    norm = cv2.resize(gray, (1200, max(1, round(gray.shape[0] * 1200 / gray.shape[1]))), interpolation=cv2.INTER_AREA)
    brightness = float(norm.mean())
    blur = float(cv2.Laplacian(norm, cv2.CV_64F).var())
    mask = ink_mask(norm)
    ink = float((mask > 0).mean())
    metrics = {"brightness": round(brightness, 1), "blur": round(blur, 1), "ink": round(ink, 5), "skew": 0.0}
    warnings = []

    def warn(code, message):
        warnings.append({"code": code, "message": message})

    if brightness < DARK_MAX:
        warn("dark", "The page is very dark. Rescan it with better lighting.")
    # faint detail but almost no edges: something is there, just badly out of focus
    smeared = blur < BLUR_MIN and float(np.median(norm) - np.percentile(norm, 0.5)) > 25
    if ink < BLANK_INK and not smeared:
        warn("blank", "No handwriting was detected on this page.")
        return warnings, metrics, img
    if blur < BLUR_MIN and brightness >= DARK_MAX:  # sharpness cannot be judged on a very dark page
        warn("blur", "The page looks blurred. Rescan it with the camera held steady and in focus.")
        if ink < BLANK_INK:
            return warnings, metrics, img
    if is_sideways(mask):
        warn("rotated", "The page appears to be turned sideways (90 degrees). Rotate it and upload again.")
        return warnings, metrics, img
    angle = skew_angle(mask)
    metrics["skew"] = angle
    if abs(angle) >= 10:
        warn("skew", "The page is noticeably tilted. Rescan it straight.")
    if abs(angle) >= 0.5:
        img = rotate(img, angle)
    if upside_down and not any(w["code"] in ("dark", "blur") for w in warnings) and upside_down(img):
        warn("upside_down", "The page appears to be upside down. Rotate it and upload again.")
    return warnings, metrics, img
