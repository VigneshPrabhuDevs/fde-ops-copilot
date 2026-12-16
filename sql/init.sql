CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS ingested_records (
    id BIGSERIAL PRIMARY KEY,
    external_id TEXT UNIQUE NOT NULL,
    vendor_name TEXT NOT NULL,
    amount NUMERIC(12, 2) NOT NULL,
    currency VARCHAR(10) NOT NULL DEFAULT 'USD',
    record_date DATE NOT NULL,
    raw_payload JSONB NOT NULL,
    batch_id TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS quarantined_records (
    id BIGSERIAL PRIMARY KEY,
    raw_payload JSONB NOT NULL,
    error_reason TEXT NOT NULL,
    batch_id TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_ingested_batch_id ON ingested_records(batch_id);
CREATE INDEX IF NOT EXISTS idx_quarantined_batch_id ON quarantined_records(batch_id);
