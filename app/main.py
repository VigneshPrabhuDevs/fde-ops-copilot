import uuid
from fastapi import FastAPI, HTTPException, UploadFile, File
from pydantic import BaseModel
from app.db import check_db_health

app = FastAPI(
    title="FDE Ops Copilot",
    version="0.1.0",
    description="Stage 1: Data plumbing, validation, and quarantine pipeline.",
)


class IngestStubResponse(BaseModel):
    batch_id: str
    status: str
    filename: str
    bytes_received: int
    message: str


@app.get("/health")
def health():
    try:
        db_status = check_db_health()
        return {
            "status": "ok",
            "db_connected": True,
            **db_status,
        }
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Database unavailable: {exc}")


@app.post("/ingest", response_model=IngestStubResponse)
async def ingest_stub(file: UploadFile = File(...)):
    content = await file.read()
    batch_id = f"batch_{uuid.uuid4().hex[:8]}"
    return IngestStubResponse(
        batch_id=batch_id,
        status="stub_received",
        filename=file.filename or "unknown",
        bytes_received=len(content),
        message="Day 1 stub active. Day 2-3 will add Pydantic validation, quarantine routing, and upserts.",
    )
