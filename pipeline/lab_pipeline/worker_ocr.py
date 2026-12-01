"""OCR stage: PDF pages or images -> text with Tesseract (Portuguese)."""
import subprocess
import tempfile
from pathlib import Path

from . import config, db
from .stage import run_worker

MAX_PAGES = 5
TIMEOUT_SECONDS = 300


def read_text(image: Path) -> str:
    result = subprocess.run(
        ["tesseract", str(image), "stdout", "-l", "por"],
        capture_output=True, text=True, check=True, timeout=TIMEOUT_SECONDS,
    )
    return result.stdout


def extract_text(document_id: int) -> str:
    content_type, content = db.get_content(document_id)
    with tempfile.TemporaryDirectory() as tmp:
        workdir = Path(tmp)
        if content_type == "application/pdf":
            pdf = workdir / "document.pdf"
            pdf.write_bytes(content)
            subprocess.run(
                ["pdftoppm", "-r", "200", "-l", str(MAX_PAGES), "-png", str(pdf), str(workdir / "page")],
                check=True, timeout=TIMEOUT_SECONDS,
            )
            images = sorted(workdir.glob("page*.png"))
        else:
            image = workdir / "document"
            image.write_bytes(content)
            images = [image]
        text = "\n".join(read_text(image) for image in images).strip()
    if not text:
        raise ValueError("no text found by OCR")
    db.update_document(document_id, ocr_text=text)
    return config.QUEUE_CLASSIFY


if __name__ == "__main__":
    run_worker("ocr", config.QUEUE_OCR, running_status="OCR", done_status="OCR_DONE", work=extract_text)
