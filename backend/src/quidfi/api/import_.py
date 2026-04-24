from __future__ import annotations

import uuid
from datetime import date, datetime, timezone

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request, UploadFile, status
from pydantic import BaseModel

from quidfi.api.deps import CurrentHouseholdDep, CurrentUserIdDep, DbDep
from quidfi.core.config import settings
from quidfi.domain.csv_parser import ParseError, detect_columns, parse_csv
from quidfi.domain.pdf_parser import parse_pdf
from quidfi.domain.ollama_parser import parse_with_ollama
from quidfi.domain.import_hash import compute_import_hash
from quidfi.domain.rule_engine import RuleSpec, TransactionCandidate, apply_rules
from quidfi.repositories.accounts import AccountRepository
from quidfi.repositories.imports import ImportRepository
from quidfi.repositories.rules import RuleRepository
from quidfi.repositories.transactions import TransactionRepository

router = APIRouter(prefix="/import", tags=["import"])


@router.post("/debug-pdf")
async def debug_pdf(
    file: UploadFile,
    _household_id: CurrentHouseholdDep,
) -> dict:
    """Returns raw pdfplumber output for a PDF — used to tune parser."""
    import io as _io
    import pdfplumber
    content = await file.read()
    result: dict = {"pages": []}
    with pdfplumber.open(_io.BytesIO(content)) as pdf:
        for i, page in enumerate(pdf.pages[:3]):  # first 3 pages only
            text = page.extract_text() or ""
            tables = page.extract_tables() or []
            words = page.extract_words()[:50]  # first 50 words with positions
            result["pages"].append({
                "page": i + 1,
                "text_sample": text[:2000],
                "table_count": len(tables),
                "tables": [
                    {"rows": t[:5]}  # first 5 rows of each table
                    for t in tables
                ],
                "words_sample": [
                    {"text": w["text"], "x0": round(w["x0"]), "top": round(w["top"])}
                    for w in words
                ],
            })
    return result


class ColumnMapping(BaseModel):
    date_col: str
    amount_col: str
    payee_col: str
    memo_col: str | None = None


class PreviewRow(BaseModel):
    row: int
    date: str
    amount: str
    payee: str
    memo: str
    import_hash: str
    is_duplicate: bool
    category_id: uuid.UUID | None = None


class PreviewError(BaseModel):
    row: int
    field: str
    message: str


class PreviewResponse(BaseModel):
    headers: list[str]
    rows: list[PreviewRow]
    errors: list[PreviewError]
    duplicate_count: int
    suggested_columns: dict[str, str | None]
    file_type: str  # "csv" or "pdf"


# Rows pre-parsed on the frontend (for PDF commits where we can't resend binary)
class ParsedRowInput(BaseModel):
    date: str
    amount: str
    payee: str
    memo: str
    import_hash: str


class CommitRequest(BaseModel):
    account_id: uuid.UUID
    filename: str
    # CSV path: send raw content + column mapping
    mapping: ColumnMapping | None = None
    csv_content: str | None = None
    # PDF path: send pre-parsed rows
    parsed_rows: list[ParsedRowInput] | None = None


class CommitResponse(BaseModel):
    batch_id: uuid.UUID
    imported: int
    skipped_duplicates: int


class BatchOut(BaseModel):
    id: uuid.UUID
    account_id: uuid.UUID
    filename: str
    imported_at: datetime
    row_count: int
    rolled_back_at: datetime | None


def _is_pdf(filename: str, content: bytes) -> bool:
    return filename.lower().endswith(".pdf") or content[:4] == b"%PDF"


@router.post("/preview", response_model=PreviewResponse)
async def preview_import(
    file: UploadFile,
    account_id: uuid.UUID,
    db: DbDep,
    household_id: CurrentHouseholdDep,
    user_id: CurrentUserIdDep,
    date_col: str | None = None,
    amount_col: str | None = None,
    payee_col: str | None = None,
    memo_col: str | None = None,
) -> PreviewResponse:
    acct_repo = AccountRepository(db)
    acct = await acct_repo.get(household_id, account_id)
    if not acct:
        raise HTTPException(status_code=404, detail="Account not found")

    content = await file.read()
    filename = file.filename or ""
    tx_repo = TransactionRepository(db)

    if _is_pdf(filename, content):
        import io as _io
        import pdfplumber as _pdfplumber
        result = parse_pdf(content)

        if not result.rows:
            # Heuristic parser found nothing — try Ollama fallback
            pages_text: list[str] = []
            with _pdfplumber.open(_io.BytesIO(content)) as _pdf:
                for _page in _pdf.pages:
                    pages_text.append(_page.extract_text() or "")
            result = await parse_with_ollama(
                pages_text,
                ollama_url=settings.ollama_url,
                model=settings.ollama_model,
            )

        if not result.rows:
            return PreviewResponse(
                headers=[],
                rows=[],
                errors=[PreviewError(row=e.row, field=e.field, message=e.message) for e in result.errors]
                       or [PreviewError(row=0, field="parse", message="Could not extract transactions. Try exporting a CSV from your bank instead.")],
                duplicate_count=0,
                suggested_columns={},
                file_type="pdf",
            )

        rows = []
        for i, row in enumerate(result.rows, start=1):
            h = compute_import_hash(str(account_id), row.date, row.amount, row.payee, row.memo)
            is_dup = await tx_repo.exists_by_hash(household_id, account_id, h)
            rows.append(PreviewRow(
                row=i, date=row.date.isoformat(), amount=str(row.amount),
                payee=row.payee, memo=row.memo, import_hash=h, is_duplicate=is_dup,
            ))

        return PreviewResponse(
            headers=[],
            rows=rows,
            errors=[PreviewError(row=e.row, field=e.field, message=e.message) for e in result.errors],
            duplicate_count=sum(1 for r in rows if r.is_duplicate),
            suggested_columns={},
            file_type="pdf",
        )

    # CSV path
    suggested = detect_columns(
        list(__import__("csv").DictReader(__import__("io").StringIO(
            content.decode("utf-8-sig")
        )).fieldnames or [])
    )
    dc = date_col or suggested.get("date_col") or ""
    ac = amount_col or suggested.get("amount_col") or ""
    pc = payee_col or suggested.get("payee_col") or ""
    mc = memo_col or suggested.get("memo_col")

    if not dc or not ac or not pc:
        return PreviewResponse(
            headers=suggested.get("headers", []) or [],
            rows=[],
            errors=[PreviewError(row=0, field="columns", message="Could not detect required columns")],
            duplicate_count=0,
            suggested_columns=suggested,
            file_type="csv",
        )

    result = parse_csv(content, date_col=dc, amount_col=ac, payee_col=pc, memo_col=mc)

    rows = []
    for i, row in enumerate(result.rows, start=2):
        h = compute_import_hash(str(account_id), row.date, row.amount, row.payee, row.memo)
        is_dup = await tx_repo.exists_by_hash(household_id, account_id, h)
        rows.append(PreviewRow(
            row=i, date=row.date.isoformat(), amount=str(row.amount),
            payee=row.payee, memo=row.memo, import_hash=h, is_duplicate=is_dup,
        ))

    return PreviewResponse(
        headers=result.headers,
        rows=rows,
        errors=[PreviewError(row=e.row, field=e.field, message=e.message) for e in result.errors],
        duplicate_count=sum(1 for r in rows if r.is_duplicate),
        suggested_columns=suggested,
        file_type="csv",
    )


@router.post("/commit", response_model=CommitResponse, status_code=status.HTTP_201_CREATED)
async def commit_import(
    body: CommitRequest,
    request: Request,
    background_tasks: BackgroundTasks,
    db: DbDep,
    household_id: CurrentHouseholdDep,
    user_id: CurrentUserIdDep,
) -> CommitResponse:
    acct_repo = AccountRepository(db)
    acct = await acct_repo.get(household_id, body.account_id)
    if not acct:
        raise HTTPException(status_code=404, detail="Account not found")

    # Build a unified list of (date, amount, payee, memo, hash) regardless of source
    from decimal import Decimal
    commit_rows: list[tuple[date, Decimal, str, str, str]] = []

    if body.parsed_rows is not None:
        # PDF path: rows already parsed on preview, sent back as JSON
        for r in body.parsed_rows:
            parsed_date = __import__("datetime").date.fromisoformat(r.date)
            commit_rows.append((parsed_date, Decimal(r.amount), r.payee, r.memo, r.import_hash))
    elif body.csv_content is not None and body.mapping is not None:
        result = parse_csv(
            body.csv_content,
            date_col=body.mapping.date_col,
            amount_col=body.mapping.amount_col,
            payee_col=body.mapping.payee_col,
            memo_col=body.mapping.memo_col,
        )
        if result.errors:
            raise HTTPException(status_code=422, detail=[
                {"row": e.row, "field": e.field, "message": e.message} for e in result.errors
            ])
        for row in result.rows:
            h = compute_import_hash(str(body.account_id), row.date, row.amount, row.payee, row.memo)
            commit_rows.append((row.date, row.amount, row.payee, row.memo, h))
    else:
        raise HTTPException(status_code=422, detail="Provide either parsed_rows (PDF) or csv_content + mapping (CSV)")

    rule_repo = RuleRepository(db)
    db_rules = await rule_repo.list(household_id)
    rule_specs = [
        RuleSpec(
            id=r.id, priority=r.priority,
            match_payee_regex=r.match_payee_regex,
            match_amount_min=r.match_amount_min,
            match_amount_max=r.match_amount_max,
            match_account_id=r.match_account_id,
            action_category_id=r.action_category_id,
            action_payee=r.action_payee,
        )
        for r in db_rules
    ]

    tx_repo = TransactionRepository(db)
    import_repo = ImportRepository(db)
    batch = await import_repo.create(
        household_id=household_id,
        account_id=body.account_id,
        filename=body.filename,
    )

    imported = 0
    skipped = 0
    new_tx_ids: list[uuid.UUID] = []
    for tx_date, amount, payee, memo, h in commit_rows:
        if await tx_repo.exists_by_hash(household_id, body.account_id, h):
            skipped += 1
            continue
        candidate = TransactionCandidate(account_id=body.account_id, amount=amount, payee=payee, memo=memo)
        candidate = apply_rules(candidate, rule_specs)
        new_tx = await tx_repo.create(
            household_id=household_id,
            user_id=user_id,
            account_id=body.account_id,
            date=tx_date,
            amount=amount,
            payee=candidate.payee,
            memo=memo,
            category_id=candidate.category_id,
            category_source="rule" if candidate.category_id is not None else None,
            import_hash=h,
            import_batch_id=batch.id,
        )
        new_tx_ids.append(new_tx.id)
        imported += 1

    batch.row_count = imported
    await db.commit()

    if imported > 0:
        from quidfi.services.categorization import run_categorization_background
        redis = request.app.state.redis
        background_tasks.add_task(
            run_categorization_background,
            redis,
            household_id,
            user_id,
            list(new_tx_ids),
        )

    return CommitResponse(batch_id=batch.id, imported=imported, skipped_duplicates=skipped)


@router.get("/batches", response_model=list[BatchOut])
async def list_batches(db: DbDep, household_id: CurrentHouseholdDep) -> list[BatchOut]:
    repo = ImportRepository(db)
    batches = await repo.list(household_id)
    return [
        BatchOut(
            id=b.id, account_id=b.account_id, filename=b.filename,
            imported_at=b.imported_at, row_count=b.row_count, rolled_back_at=b.rolled_back_at,
        )
        for b in batches
    ]


@router.delete("/batches/{batch_id}", status_code=status.HTTP_204_NO_CONTENT)
async def rollback_batch(
    batch_id: uuid.UUID,
    db: DbDep,
    household_id: CurrentHouseholdDep,
    user_id: CurrentUserIdDep,
) -> None:
    repo = ImportRepository(db)
    batch = await repo.get(household_id, batch_id)
    if not batch:
        raise HTTPException(status_code=404, detail="Batch not found")
    if batch.rolled_back_at:
        raise HTTPException(status_code=409, detail="Batch already rolled back")
    await repo.rollback(batch)
    await db.commit()
