CREATE TABLE IF NOT EXISTS documents (
    id              BIGSERIAL PRIMARY KEY,
    filename        TEXT        NOT NULL,
    content_type    TEXT        NOT NULL,
    content         BYTEA       NOT NULL,
    status          TEXT        NOT NULL DEFAULT 'RECEIVED',
    ocr_text        TEXT,
    doc_type        TEXT,
    type_confidence REAL,
    fields          JSONB,
    error           TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS document_events (
    id          BIGSERIAL   PRIMARY KEY,
    document_id BIGINT      NOT NULL REFERENCES documents (id) ON DELETE CASCADE,
    stage       TEXT        NOT NULL,
    host        TEXT        NOT NULL,
    node        TEXT        NOT NULL,
    started_at  TIMESTAMPTZ NOT NULL,
    finished_at TIMESTAMPTZ NOT NULL,
    ok          BOOLEAN     NOT NULL,
    detail      TEXT
);

CREATE INDEX IF NOT EXISTS document_events_document_id ON document_events (document_id);
