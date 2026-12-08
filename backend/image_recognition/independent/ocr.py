"""
C3 - Image recognition: read the text of a job posting (or a scanned resume)
from a screenshot or photo.

Uses Tesseract OCR 5 (free, runs on the laptop). The portable copy in
tools/tesseract/ is used automatically (python -m scripts.setup_tesseract);
otherwise set TESSERACT_CMD in .env, or put tesseract on PATH.
"""
from __future__ import annotations

import io
import os
from pathlib import Path

SUPPORTED_IMAGES = (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff")

# Page segmentation modes tried in order: 6 = one block of text (screenshots of a
# posting), 3 = automatic layout (photos, two-column pages). The result with the
# most confident words wins.
PSM_ORDER = (6, 3)
MIN_WORDS_FOR_FIRST_TRY = 40
MIN_WORD_CONFIDENCE = 30.0  # words below this are noise (borders, icons, shadows)


class OCRUnavailable(Exception):
    pass


def tessdata_dir_for(tesseract_cmd: str) -> str | None:
    """tools/tesseract/tesseract.exe -> tools/tesseract/tessdata (portable copy)."""
    if not tesseract_cmd:
        return None
    candidate = Path(tesseract_cmd).resolve().parent / "tessdata"
    return str(candidate) if candidate.is_dir() else None


def configure(tesseract_cmd: str = ""):
    """Point pytesseract at the chosen tesseract and its language files."""
    try:
        import pytesseract
    except ImportError as exc:
        raise OCRUnavailable("Install pillow and pytesseract (pip install -r requirements.txt).") from exc
    # Always set it: an empty value means "tesseract on PATH", not "whatever was used last time".
    pytesseract.pytesseract.tesseract_cmd = tesseract_cmd or "tesseract"
    if tesseract_cmd:
        # The tessdata folder next to the chosen tesseract always matches it, so it wins over an old
        # TESSDATA_PREFIX left behind by another Tesseract install.
        tessdata = tessdata_dir_for(tesseract_cmd)
        if tessdata:
            os.environ["TESSDATA_PREFIX"] = tessdata
    return pytesseract


def tesseract_version(tesseract_cmd: str = "") -> str | None:
    """'5.4.0...' or None when tesseract cannot be run."""
    try:
        pytesseract = configure(tesseract_cmd)
        return str(pytesseract.get_tesseract_version()).splitlines()[0]
    except (Exception, SystemExit):  # noqa: BLE001 - not installed, wrong path, odd version text
        return None


# Below this mean word confidence a read is not clear; the other ways up are tried too.
CLEAR_READ_CONFIDENCE = 75.0
# Below this the text is mostly guesses (blurred photo, wrong way up): it is not used.
MIN_USABLE_CONFIDENCE = 55.0


def preprocess(image):
    """Grayscale + upscale small screenshots + light contrast for better OCR."""
    from PIL import ImageOps

    img = ImageOps.exif_transpose(image)
    if img.mode in ("RGBA", "LA", "P"):
        # Transparent screenshots: put them on white, or the text can disappear.
        from PIL import Image

        rgba = img.convert("RGBA")
        background = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
        img = Image.alpha_composite(background, rgba)
    img = img.convert("L")
    if img.width < 1400:
        scale = 1400 / img.width
        img = img.resize((int(img.width * scale), int(img.height * scale)))
    img = ImageOps.autocontrast(img)
    return img


def words_to_text(data: dict, min_conf: float = MIN_WORD_CONFIDENCE) -> tuple[str, float | None, int]:
    """
    Rebuild the lines of text from pytesseract.image_to_data output.
    Returns (text, mean confidence of the kept words, number of kept words).
    """
    lines: dict[tuple, list[str]] = {}
    order: list[tuple] = []
    confs: list[float] = []
    for i, word in enumerate(data.get("text", [])):
        word = (word or "").strip()
        try:
            conf = float(data["conf"][i])
        except (KeyError, IndexError, TypeError, ValueError):
            conf = -1.0
        if not word or conf < min_conf:
            continue
        key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
        if key not in lines:
            lines[key] = []
            order.append(key)
        lines[key].append(word)
        confs.append(conf)
    text_lines: list[str] = []
    last_block = None
    for key in order:
        if last_block is not None and key[0] != last_block:
            text_lines.append("")  # blank line between blocks keeps the posting's sections apart
        text_lines.append(" ".join(lines[key]))
        last_block = key[0]
    mean = round(sum(confs) / len(confs), 1) if confs else None
    return "\n".join(text_lines).strip(), mean, len(confs)


def _ocr_once(pytesseract, image, psm: int, languages: str) -> dict:
    data = pytesseract.image_to_data(
        image, lang=languages, config=f"--psm {psm}", output_type=pytesseract.Output.DICT
    )
    text, confidence, words = words_to_text(data)
    return {"text": text, "confidence": confidence, "words": words, "psm": psm}


def open_image(data: bytes):
    try:
        from PIL import Image, UnidentifiedImageError
    except ImportError as exc:
        raise OCRUnavailable("Install pillow (pip install -r requirements.txt).") from exc
    try:
        image = Image.open(io.BytesIO(data))
        image.load()
    except (UnidentifiedImageError, OSError) as exc:
        raise ValueError("The file is not a readable image.") from exc
    return image


def read_image(image, tesseract_cmd: str = "", languages: str = "eng") -> dict:
    """OCR an already opened PIL image. Tries PSM 6, then PSM 3 if little was read."""
    pytesseract = configure(tesseract_cmd)
    processed = preprocess(image)
    best: dict | None = None

    def score(r: dict) -> float:
        # Confidence counts twice: a sideways photo gives MORE words, but they are nonsense.
        return r["words"] * (r["confidence"] or 0) ** 2

    try:
        for psm in PSM_ORDER:
            result = _ocr_once(pytesseract, processed, psm, languages)
            if best is None or score(result) > score(best):
                best = result
            if result["words"] >= MIN_WORDS_FOR_FIRST_TRY:
                break
        if best["words"] < MIN_WORDS_FOR_FIRST_TRY or (best["confidence"] or 0) < CLEAR_READ_CONFIDENCE:
            # A phone photo taken sideways or upside down reads as nonsense: try the other ways up.
            for angle in (90, 270, 180):
                turned = _ocr_once(pytesseract, preprocess(image.rotate(angle, expand=True)), PSM_ORDER[0], languages)
                if score(turned) > score(best) * 1.2:
                    best = {**turned, "rotated": angle}
    except pytesseract.TesseractNotFoundError as exc:
        raise OCRUnavailable(
            "Tesseract OCR is not installed. Run: python -m scripts.setup_tesseract "
            "(installs it inside the Irish folder), or set TESSERACT_CMD in .env."
        ) from exc
    except pytesseract.TesseractError as exc:
        raise OCRUnavailable(f"Tesseract could not read the image: {exc}") from exc
    assert best is not None
    return {**best, "width": image.width, "height": image.height}


def image_to_text(data: bytes, tesseract_cmd: str = "", languages: str = "eng") -> dict:
    """Image bytes -> {'text', 'confidence', 'words', 'psm', 'width', 'height'}."""
    return read_image(open_image(data), tesseract_cmd, languages)


def pdf_images_to_text(pdf_data: bytes, tesseract_cmd: str = "", languages: str = "eng",
                       max_pages: int = 5) -> dict:
    """
    Scanned PDF (each page is a picture) -> text, by OCR of the page images.
    Used when a resume PDF has no text layer.
    """
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(pdf_data))
    texts, confs = [], []
    for page in list(reader.pages)[:max_pages]:
        images = sorted(page.images, key=lambda im: len(im.data), reverse=True)
        if not images:
            continue
        try:
            result = image_to_text(images[0].data, tesseract_cmd, languages)  # biggest image = the page scan
        except ValueError:
            continue
        if result["text"]:
            texts.append(result["text"])
            if result["confidence"] is not None:
                confs.append(result["confidence"])
    return {
        "text": "\n\n".join(texts).strip(),
        "confidence": round(sum(confs) / len(confs), 1) if confs else None,
        "pages": len(texts),
    }
