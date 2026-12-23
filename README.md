# fde-ops-copilot

A production-grade, Dockerized Forward Deployed Engineering (FDE) AI Operations Copilot built with **FastAPI**, **PostgreSQL (`pgvector`)**, and **Pydantic v2**. It turns messy operational CSVs and multi-page PDFs into idempotent, auditable records—laying the foundation for hybrid RAG, automated evaluations, and Cloud Run deployment.

## Architecture Flow (Phase 1)

```mermaid
flowchart LR
  A["CSV / PDF Upload<br/>POST /ingest"] --> B["Pydantic v2 Layer<br/>Normalize & Split"]
  B --> C["PostgreSQL<br/>ingested_records<br/>(ON CONFLICT DO NOTHING)"]
  B --> D["PostgreSQL<br/>quarantined_records<br/>(raw_payload + error)"]
  D --> E["Audit API<br/>GET /quarantine"]
```

## Quickstart

### 1. Configure Environment

```bash
cp .env.example .env
```

### 2. Start Services with Docker Compose

```bash
docker compose up --build -d
```

Verify both containers are running and check API health:

```bash
docker compose ps
curl -s http://localhost:8000/health | python3 -m json.tool
```

### 3. Run Unit Tests Locally

```bash
python -m pytest -v
```

## Idempotent Ingestion Proof (Phase 1 Exit Gate)

Re-ingesting the same 9-row messy CSV (`fixtures/dirty_invoices.csv`) twice produces **zero duplicate valid records** in PostgreSQL:

### Run 1 — First Upload

```bash
curl -s -X POST http://localhost:8000/ingest \
  -F "file=@fixtures/dirty_invoices.csv" | python3 -m json.tool
```

```json
{
  "batch_id": "batch_06edacd1",
  "filename": "dirty_invoices.csv",
  "file_type": "csv",
  "total_seen": 9,
  "accepted": 3,
  "quarantined": 6,
  "duplicates_skipped": 0
}
```

### Run 2 — Duplicate Upload (Same File)

```bash
curl -s -X POST http://localhost:8000/ingest \
  -F "file=@fixtures/dirty_invoices.csv" | python3 -m json.tool
```

```json
{
  "batch_id": "batch_6fc63b92",
  "filename": "dirty_invoices.csv",
  "file_type": "csv",
  "total_seen": 9,
  "accepted": 0,
  "quarantined": 6,
  "duplicates_skipped": 3
}
```

### Audit Quarantined Rows

```bash
curl -s http://localhost:8000/quarantine | python3 -m json.tool
```

### Upload Multi-Page PDF

```bash
curl -s -X POST http://localhost:8000/ingest \
  -F "file=@fixtures/sample_ops_report.pdf" | python3 -m json.tool
```

## Project Structure

```text
fde-ops-copilot/
├── app/
│   ├── __init__.py
│   ├── contracts.py      # Pydantic v2 normalizers + batch splitter
│   ├── db.py             # Idempotent upserts + quarantine queries
│   └── main.py           # FastAPI endpoints (/health, /ingest, /quarantine)
├── fixtures/
│   ├── dirty_invoices.csv
│   ├── generate_sample_pdf.py
│   └── sample_ops_report.pdf
├── sql/
│   └── init.sql          # Schema + UNIQUE constraint on external_id
├── tests/
│   ├── __init__.py
│   └── test_contracts.py
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
└── .env.example
```

## Roadmap

- [x] **Phase 1 (Days 1–3):** FastAPI skeleton, Dockerized PostgreSQL (`pgvector`), Pydantic v2 contracts, idempotent CSV/PDF ingestion, quarantine audit endpoint
- [ ] **Phase 2 (Days 4–7):** Multi-page PDF chunking, `pgvector` indexing, hybrid retrieval (`/query` with citations), golden eval dataset
- [ ] **Phase 3 (Days 8–11):** FastMCP & human-in-the-loop guardrails
- [ ] **Phase 4 (Days 12–14):** Google Cloud Run deployment & portfolio case study
