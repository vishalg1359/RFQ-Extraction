from __future__ import annotations

import asyncio
import re

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, TypeAdapter

from app.email_parser import parse_eml
from app.llm_extractor import extract_with_llm
from app.schemas import STUB_CONFIDENCE, IngestResult
from app.store import store
from app.verifier import add_grounding_warnings


class BatchIngestItem(BaseModel):
    filename: str | None
    result: IngestResult


class BatchIngestResponse(BaseModel):
    count: int
    results: list[BatchIngestItem]


app = FastAPI(title="RFQ Ingestion MVP")
templates = Jinja2Templates(directory="app/templates")
_RESULT_ADAPTER = TypeAdapter(IngestResult)

# Bound on how many uploaded emails are processed at once. Each email's work is
# dominated by a blocking LLM call, so processing a batch concurrently is a real
# latency win; the cap keeps us from firing an unbounded number of parallel API
# calls (rate limits) when someone drops in a large batch.
_UPLOAD_CONCURRENCY = 5


@app.post("/ingest", response_model=IngestResult)
async def ingest_raw_email(request: Request):
    """Required endpoint: accepts raw .eml bytes for one email."""
    raw_bytes = await request.body()

    if not raw_bytes:
        raise HTTPException(
            status_code=400,
            detail="Request body must contain raw .eml bytes",
        )

    try:
        result = _process_email(raw_bytes, filename=None)
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Extraction failed: {exc}",
        ) from exc

    return result.model_dump(mode="json")


@app.post("/ingest-upload")
async def ingest_upload(request: Request, files: list[UploadFile] = File(...)):
    """Dashboard endpoint: accepts one or many uploaded .eml files."""
    if not files:
        raise HTTPException(status_code=400, detail="Upload at least one .eml file")

    # Read the uploads first (fast, disk/network), then fan the per-email work
    # out concurrently. Order is preserved because asyncio.gather returns results
    # in the order the coroutines were passed in.
    raw_items = [(file.filename, await file.read()) for file in files]
    semaphore = asyncio.Semaphore(_UPLOAD_CONCURRENCY)

    outcomes = await asyncio.gather(
        *(_process_upload(filename, raw_bytes, semaphore) for filename, raw_bytes in raw_items)
    )

    results = [item for _, item in outcomes]
    processed = sum(1 for status, _ in outcomes if status == "processed")
    empty = sum(1 for status, _ in outcomes if status == "empty")
    failed = sum(1 for status, _ in outcomes if status == "failed")

    if _wants_html(request):
        return RedirectResponse(
            url=f"/?processed={processed}&empty={empty}&failed={failed}",
            status_code=303,
        )

    return BatchIngestResponse(count=len(results), results=results).model_dump(mode="json")


@app.post("/ingest-file", response_model=IngestResult)
async def ingest_uploaded_email(request: Request, file: UploadFile = File(...)):
    """Backward-compatible single-file upload endpoint."""
    raw_bytes = await file.read()

    if not raw_bytes:
        raise HTTPException(status_code=400, detail="Uploaded file was empty")

    result = _process_email(raw_bytes, filename=file.filename)

    if _wants_html(request):
        return RedirectResponse(url="/?processed=1&empty=0&failed=0", status_code=303)

    return result.model_dump(mode="json")


@app.post("/ingest-batch", response_model=BatchIngestResponse)
async def ingest_uploaded_email_batch(request: Request, files: list[UploadFile] = File(...)):
    """Backward-compatible batch endpoint. Dashboard uses /ingest-upload."""
    return await ingest_upload(request, files)


@app.post("/clear-results")
async def clear_results():
    store.clear()
    return RedirectResponse(url="/", status_code=303)


@app.get("/", response_class=HTMLResponse)
async def dashboard(request: Request):
    return templates.TemplateResponse(
        "dashboard.html",
        {
            "request": request,
            "items": store.all(),
            "processed": request.query_params.get("processed"),
            "empty": request.query_params.get("empty"),
            "failed": request.query_params.get("failed"),
        },
    )


async def _process_upload(
    filename: str | None,
    raw_bytes: bytes,
    semaphore: asyncio.Semaphore,
) -> tuple[str, BatchIngestItem]:
    """Process one uploaded email, returning (status, item) for tallying.

    The blocking extraction runs in a worker thread so a batch is handled
    concurrently rather than one email blocking the next.
    """
    if not raw_bytes:
        result = _non_rfq_result(STUB_CONFIDENCE, "Uploaded file was empty")
        store.add(
            result,
            filename=filename,
            source_text="",
            source_meta={"from": None, "subject": None},
        )
        return "empty", BatchIngestItem(filename=filename, result=result)

    async with semaphore:
        try:
            result = await asyncio.to_thread(_process_email, raw_bytes, filename)
            return "processed", BatchIngestItem(filename=filename, result=result)
        except Exception as exc:
            source_text = _safe_decode(raw_bytes)
            result = _non_rfq_result(STUB_CONFIDENCE, f"Ingestion failed: {exc}")
            store.add(
                result,
                filename=filename,
                source_text=source_text,
                source_meta=_extract_source_meta(source_text),
            )
            return "failed", BatchIngestItem(filename=filename, result=result)


def _process_email(raw_bytes: bytes, filename: str | None) -> IngestResult:
    parsed = parse_eml(raw_bytes)
    source_text = parsed.combined_source_text
    source_meta = _extract_source_meta(source_text)

    result = extract_with_llm(source_text)
    result = add_grounding_warnings(result, source_text)

    store.add(
        result,
        filename=filename,
        source_text=source_text,
        source_meta=source_meta,
    )

    return result


def _non_rfq_result(confidence: float, reason: str) -> IngestResult:
    return _RESULT_ADAPTER.validate_python(
        {
            "isRfq": False,
            "confidence": confidence,
            "reason": reason,
        }
    )


def _wants_html(request: Request) -> bool:
    return "text/html" in request.headers.get("accept", "")


def _safe_decode(raw_bytes: bytes) -> str:
    return raw_bytes.decode("utf-8", errors="replace")


def _extract_source_meta(source_text: str) -> dict[str, str | None]:
    """Best-effort metadata extraction for dashboard context only.

    This does not change the API contract. It only helps operators understand
    skipped/non-RFQ rows.
    """
    return {
        "from": _find_header_value(source_text, ["from", "sender"]),
        "subject": _find_header_value(source_text, ["subject"]),
    }


def _find_header_value(source_text: str, header_names: list[str]) -> str | None:
    for header_name in header_names:
        pattern = rf"(?im)^\s*{re.escape(header_name)}\s*:\s*(.+?)\s*$"
        match = re.search(pattern, source_text)
        if match:
            return match.group(1).strip()

    return None