fde-ops-copilot

A production-grade, Dockerized Forward Deployed Engineering (FDE) AI Operations Copilot built with FastAPI, PostgreSQL (pgvector), and Pydantic v2. It turns messy operational CSVs and multi-page PDFs into idempotent, auditable records—laying the foundation for hybrid RAG, automated evaluations, and Cloud Run deployment.

Architecture Flow (Phase 1)

  CSV / PDF Upload (POST /ingest)
              │
              ▼
   ┌─────────────────────┐
   │  Pydantic v2 Layer  │  Normalize currency, Decimal amounts, ISO dates
   │   (app/contracts)   │  Catch within-batch duplicate external_ids
   └──────────┬──────────┘
              │
      ┌───────┴────────────────┐
      ▼                        ▼
Valid Records          Malformed / Duplicate Rows
      │                        │
      ▼                        ▼
PostgreSQL                 PostgreSQL
ingested_records           quarantined_records
(ON CONFLICT DO NOTHING)   (raw_payload + error_reason + batch_id)
      │                        │
      └───────┬────────────────┘
              ▼
   Batch Summary & Audit (GET /quarantine)


Quickstart

1. Configure Environment

cp .env.example .env


2. Start Services with Docker Compose

docker compose up --build -d


Verify both containers are running and check API health:

docker compose ps
curl -s http://localhost:8000/health | python3 -m json.tool


3. Run Unit Tests Locally

python -m pip install -r requirements.txt
python fixtures/generate_sample_pdf.py
python -m pytest -v


Idempotency & Quarantine Proof

Re-ingesting the exact same 9-row messy file (fixtures/dirty_invoices.csv) twice produces zero duplicate valid records.

Run 1 — First Upload

curl -s -X POST http://localhost:8000/ingest -F "file=@fixtures/dirty_invoices.csv" | python3 -m json.tool


{
    "batch_id": "batch_06edacd1",
    "filename": "dirty_invoices.csv",
    "file_type": "csv",
    "total_seen": 9,
    "accepted": 3,
    "quarantined": 6,
    "duplicates_skipped": 0
}


Run 2 — Duplicate Re-Upload

curl -s -X POST http://localhost:8000/ingest -F "file=@fixtures/dirty_invoices.csv" | python3 -m json.tool


{
    "batch_id": "batch_6fc63b92",
    "filename": "dirty_invoices.csv",
    "file_type": "csv",
    "total_seen": 9,
    "accepted": 0,
    "quarantined": 6,
    "duplicates_skipped": 3
}


Inspect PostgreSQL & Quarantine Audit

# Confirm only 3 canonical rows exist in ingested_records
docker compose exec -T db psql -U fde_user -d fde_ops -c \
  "SELECT external_id, vendor_name, amount, currency, record_date FROM ingested_records ORDER BY external_id;"

# Inspect rejected rows with raw_payload and field-level error reasons
curl -s http://localhost:8000/quarantine | python3 -m json.tool


 external_id |   vendor_name   | amount  | currency | record_date
-------------+-----------------+---------+----------+-------------
 INV-1001    | Acme Cloud      | 1250.50 | USD      | 2026-12-01
 INV-1002    | Globex Systems  |  840.00 | EUR      | 2026-12-02
 INV-1003    | Initech Ops     |  310.25 | USD      | 2026-12-03
(3 rows)


PDF Extraction Check

curl -s -X POST http://localhost:8000/ingest -F "file=@fixtures/sample_ops_report.pdf" | python3 -m json.tool


Tech Stack

API: FastAPI, Uvicorn, Pydantic v2

Database: PostgreSQL with pgvector (Docker Compose), psycopg

Document Parsing: pypdf

Testing: pytest

Project Structure

fde-ops-copilot/
├── app/
│   ├── __init__.py
│   ├── contracts.py      # Pydantic v2 normalizers & batch splitter
│   ├── db.py             # Parameterized psycopg helpers (upsert & quarantine)
│   └── main.py           # FastAPI endpoints (/health, /ingest, /quarantine)
├── fixtures/
│   ├── dirty_invoices.csv
│   ├── generate_sample_pdf.py
│   └── sample_ops_report.pdf
├── sql/
│   └── init.sql          # Initial schema & constraints
├── tests/
│   ├── __init__.py
│   └── test_contracts.py
├── .env.example
├── docker-compose.yml
├── Dockerfile
└── requirements.txt


Roadmap

[x] Phase 1 — Backend & Data Plumbing: FastAPI skeleton, Dockerized PostgreSQL (pgvector), Pydantic v2 contracts, idempotent CSV/PDF ingestion, quarantine audit endpoint.

[ ] Phase 2 — Production RAG & Evaluation Harness: PDF chunking pipeline, pgvector indexing, hybrid retrieval (vector + keyword), cited /query endpoint, golden eval runner.

[ ] Phase 3 — Guardrails & Agents: FastMCP integration and human-in-the-loop (HITL) guardrails.

[ ] Phase 4 — Deployment & Portfolio: Google Cloud Run deployment and case study.
