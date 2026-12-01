"""HTTP API and upload page. Stores the file in PostgreSQL and queues it for OCR."""
import mimetypes
from pathlib import Path

from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.responses import FileResponse
from prometheus_client import Counter, make_asgi_app
from prometheus_client.core import REGISTRY, GaugeMetricFamily

from . import config, db, queues

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
ACCEPTED_TYPES = {"application/pdf", "image/png", "image/jpeg", "image/tiff"}
STATIC_DIR = Path(__file__).parent / "static"
ALL_STATUSES = ("RECEIVED", "OCR", "OCR_DONE", "CLASSIFYING", "CLASSIFIED", "EXTRACTING", "DONE", "FAILED")

DOCUMENTS_RECEIVED = Counter("pipeline_documents_received_total", "Documents received by the API", ["source"])


class DocumentStatusCollector:
    """Exposes how many documents are in each status, read from the database at scrape time."""

    @staticmethod
    def _family() -> GaugeMetricFamily:
        return GaugeMetricFamily("pipeline_documents", "Documents in each status", labels=["status"])

    def describe(self):
        yield self._family()

    def collect(self):
        family = self._family()
        try:
            counts = db.status_counts()
        except Exception:
            return
        for status in ALL_STATUSES:
            family.add_metric([status], counts.get(status, 0))
        yield family


REGISTRY.register(DocumentStatusCollector())

app = FastAPI(title="Pipeline de documentos")
app.mount("/metrics", make_asgi_app())


def submit(filename: str, content_type: str, content: bytes, source: str) -> dict:
    if content_type not in ACCEPTED_TYPES:
        raise HTTPException(415, f"Tipo de arquivo não aceito: {content_type}")
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "Arquivo maior que 10 MB")
    document_id = db.create_document(filename, content_type, content)
    queues.publish_once(config.QUEUE_OCR, document_id)
    DOCUMENTS_RECEIVED.labels(source).inc()
    return {"id": document_id}


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(STATIC_DIR / "index.html")


@app.post("/api/documents")
async def upload(file: UploadFile):
    content = await file.read()
    content_type = file.content_type or mimetypes.guess_type(file.filename or "")[0] or ""
    return submit(file.filename or "sem-nome", content_type, content, source="upload")


@app.get("/api/documents")
def list_documents():
    return db.list_documents()


def normalize(text: str) -> str:
    return " ".join(text.upper().split())


def check_grounding(fields: dict | None, ocr_text: str | None) -> dict[str, bool]:
    """True when the extracted value appears in the OCR text, so the UI can flag hallucinations."""
    if not fields or not ocr_text:
        return {}
    source = normalize(ocr_text)
    return {name: normalize(value) in source for name, value in fields.items() if value}


@app.get("/api/documents/{document_id}")
def get_document(document_id: int):
    document = db.get_document(document_id)
    if document is None:
        raise HTTPException(404, "Documento não encontrado")
    document["field_checks"] = check_grounding(document["fields"], document["ocr_text"])
    return document


@app.post("/api/documents/{document_id}/retry")
def retry_document(document_id: int):
    """Requeues a failed document at the stage where it stopped."""
    document = db.get_document(document_id)
    if document is None:
        raise HTTPException(404, "Documento não encontrado")
    if document["status"] not in ("FAILED", "DONE"):
        raise HTTPException(409, "O documento ainda está sendo processado")
    if not document["ocr_text"]:
        status, queue = "RECEIVED", config.QUEUE_OCR
    elif not document["doc_type"]:
        status, queue = "OCR_DONE", config.QUEUE_CLASSIFY
    else:
        status, queue = "CLASSIFIED", config.QUEUE_EXTRACT
    db.update_document(document_id, status=status, error=None)
    queues.publish_once(queue, document_id)
    return {"id": document_id, "queue": queue}


@app.get("/api/examples")
def list_examples():
    return sorted(path.name for path in Path(config.EXAMPLES_DIR).iterdir() if path.is_file())


@app.post("/api/examples/{name}")
def submit_example(name: str):
    path = Path(config.EXAMPLES_DIR) / name
    if path.parent != Path(config.EXAMPLES_DIR) or not path.is_file():
        raise HTTPException(404, "Exemplo não encontrado")
    content_type = mimetypes.guess_type(path.name)[0] or ""
    return submit(path.name, content_type, path.read_bytes(), source="example")


@app.get("/api/overview")
def overview():
    try:
        depths = queues.queue_depths()
    except Exception:
        depths = None
    return {"statuses": db.status_counts(), "queues": depths}


@app.get("/api/health")
def health():
    db.status_counts()
    queues.queue_depths()
    return {"status": "ok", "host": config.HOST_NAME, "node": config.NODE_NAME}
