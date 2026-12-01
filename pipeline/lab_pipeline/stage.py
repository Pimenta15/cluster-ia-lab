"""Shared wrapper for the worker stages: status updates, timing events and metrics."""
import logging
from datetime import datetime, timezone

from prometheus_client import Counter, Histogram, start_http_server

from . import config, db, queues

STAGE_SECONDS = Histogram(
    "pipeline_stage_seconds", "Time spent in each pipeline stage", ["stage"],
    buckets=(0.5, 1, 2, 5, 10, 20, 40, 80, 160, 320),
)
STAGE_TOTAL = Counter("pipeline_stage_total", "Documents processed per stage", ["stage", "result"])

log = logging.getLogger(__name__)


def run_worker(stage: str, queue: str, running_status: str, done_status: str, work) -> None:
    """Consume `queue` forever; `work(document_id)` returns the next queue or None."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    start_http_server(config.METRICS_PORT)

    def handle(document_id: int):
        started_at = datetime.now(timezone.utc)
        db.update_document(document_id, status=running_status)
        try:
            with STAGE_SECONDS.labels(stage).time():
                next_queue = work(document_id)
        except Exception as exc:
            finished_at = datetime.now(timezone.utc)
            log.exception("document %s failed in stage %s", document_id, stage)
            db.update_document(document_id, status="FAILED", error=f"{stage}: {exc}")
            db.record_event(document_id, stage, started_at, finished_at, ok=False, detail=str(exc)[:500])
            STAGE_TOTAL.labels(stage, "error").inc()
            raise
        finished_at = datetime.now(timezone.utc)
        db.update_document(document_id, status=done_status)
        db.record_event(document_id, stage, started_at, finished_at, ok=True)
        STAGE_TOTAL.labels(stage, "ok").inc()
        log.info("document %s done in stage %s (%.1fs)", document_id, stage,
                 (finished_at - started_at).total_seconds())
        return next_queue

    queues.consume(queue, handle)
