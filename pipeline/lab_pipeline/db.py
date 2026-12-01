from contextlib import contextmanager
from datetime import datetime

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from . import config


@contextmanager
def connect():
    with psycopg.connect(config.DB_DSN, autocommit=True, row_factory=dict_row) as conn:
        yield conn


def create_document(filename: str, content_type: str, content: bytes) -> int:
    with connect() as conn:
        row = conn.execute(
            "INSERT INTO documents (filename, content_type, content) VALUES (%s, %s, %s) RETURNING id",
            (filename, content_type, content),
        ).fetchone()
    return row["id"]


def get_content(document_id: int) -> tuple[str, bytes]:
    with connect() as conn:
        row = conn.execute(
            "SELECT content_type, content FROM documents WHERE id = %s", (document_id,)
        ).fetchone()
    if row is None:
        raise LookupError(f"document {document_id} not found")
    return row["content_type"], bytes(row["content"])


def get_document(document_id: int) -> dict | None:
    with connect() as conn:
        document = conn.execute(
            """SELECT id, filename, content_type, status, ocr_text, doc_type, type_confidence,
                      fields, error, created_at, updated_at
               FROM documents WHERE id = %s""",
            (document_id,),
        ).fetchone()
        if document is None:
            return None
        document["events"] = conn.execute(
            """SELECT stage, host, node, started_at, finished_at, ok, detail
               FROM document_events WHERE document_id = %s ORDER BY id""",
            (document_id,),
        ).fetchall()
    return document


def list_documents(limit: int = 50) -> list[dict]:
    with connect() as conn:
        return conn.execute(
            """SELECT id, filename, status, doc_type, type_confidence, created_at, updated_at
               FROM documents ORDER BY id DESC LIMIT %s""",
            (limit,),
        ).fetchall()


def update_document(document_id: int, **values) -> None:
    if "fields" in values and values["fields"] is not None:
        values["fields"] = Jsonb(values["fields"])
    assignments = ", ".join(f"{column} = %s" for column in values)
    with connect() as conn:
        conn.execute(
            f"UPDATE documents SET {assignments}, updated_at = now() WHERE id = %s",
            (*values.values(), document_id),
        )


def record_event(document_id: int, stage: str, started_at: datetime, finished_at: datetime,
                 ok: bool, detail: str = "") -> None:
    with connect() as conn:
        conn.execute(
            """INSERT INTO document_events
               (document_id, stage, host, node, started_at, finished_at, ok, detail)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
            (document_id, stage, config.HOST_NAME, config.NODE_NAME, started_at, finished_at, ok, detail),
        )


def status_counts() -> dict[str, int]:
    with connect() as conn:
        rows = conn.execute("SELECT status, count(*) AS total FROM documents GROUP BY status").fetchall()
    return {row["status"]: row["total"] for row in rows}
