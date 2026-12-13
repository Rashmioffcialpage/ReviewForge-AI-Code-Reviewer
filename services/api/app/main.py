from fastapi import Depends
from services.api.app.auth import current_user
from services.api.app import access

from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, File, HTTPException, UploadFile
from pydantic import BaseModel

ROOT = Path(__file__).resolve().parents[3]
UPLOADS = ROOT / "storage/uploads"

MAX_UPLOAD_BYTES = 1_000_000
ALLOWED_EXTENSIONS = {".diff", ".patch"}

app = FastAPI(title="ReviewForge API", version="0.1.0")


class UploadResponse(BaseModel):
    upload_id: str
    filename: str
    bytes_received: int
    status: str


@app.get("/")
def home():
    return {
        "service": "ReviewForge",
        "docs": "/docs",
        "health": "/health",
    }


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/uploads", response_model=UploadResponse, status_code=201)
async def upload_diff(file: UploadFile = File(...), user: dict = Depends(current_user)):
    try:
        filename = Path(file.filename or "upload").name
        extension = Path(filename).suffix.lower()

        if extension not in ALLOWED_EXTENSIONS:
            raise HTTPException(
                status_code=415,
                detail="Upload a .diff or .patch file.",
            )

        contents = await file.read(MAX_UPLOAD_BYTES + 1)

        if len(contents) > MAX_UPLOAD_BYTES:
            raise HTTPException(
                status_code=413,
                detail="File exceeds the 1 MB upload limit.",
            )

        if not contents.strip():
            raise HTTPException(status_code=422, detail="File is empty.")

        try:
            text = contents.decode("utf-8")
        except UnicodeDecodeError:
            raise HTTPException(
                status_code=422,
                detail="File must contain UTF-8 text.",
            )

        if "\x00" in text:
            raise HTTPException(
                status_code=422,
                detail="Binary content is not supported.",
            )

        # Basic format screening; structural parsing comes next.
        if not all(
            marker in text
            for marker in ("--- ", "+++ ", "@@")
        ):
            raise HTTPException(
                status_code=422,
                detail="File does not appear to contain a unified diff.",
            )

        upload_id = uuid4().hex
        UPLOADS.mkdir(parents=True, exist_ok=True)

        # Use a generated filename rather than a user-controlled path.
        destination = UPLOADS / f"{upload_id}.diff"
        destination.write_bytes(contents)
        access.register_upload(upload_id, user["id"])

        return UploadResponse(
            upload_id=upload_id,
            filename=filename,
            bytes_received=len(contents),
            status="uploaded",
        )
    finally:
        await file.close()


@app.get("/uploads/{upload_id}/changes")
def upload_changes(upload_id: str, user: dict = Depends(current_user)):
    from services.api.app.diff_parser import parse_diff

    if (
        len(upload_id) != 32
        or any(character not in "0123456789abcdef" for character in upload_id)
    ):
        raise HTTPException(status_code=422, detail="Invalid upload ID.")

    access.require_upload(upload_id, user["id"])
    path = UPLOADS / f"{upload_id}.diff"
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Upload not found.")

    try:
        return parse_diff(path.read_text(encoding="utf-8"))
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error))


class ReviewRequest(BaseModel):
    upload_id: str = __import__("pydantic").Field(
        pattern=r"^[0-9a-f]{32}$"
    )


@app.post("/reviews", status_code=202)
def create_review(body: ReviewRequest, user: dict = Depends(current_user)):
    from services.api.app.llm import configured_mode
    mode = configured_mode()
    from redis.exceptions import RedisError
    from services.api.app.diff_parser import parse_diff
    from services.api.app.job_queue import review_queue

    access.require_upload(body.upload_id, user["id"])
    path = UPLOADS / f"{body.upload_id}.diff"
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Upload not found.")

    text = path.read_text(encoding="utf-8")
    try:
        parse_diff(text)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error))

    job_id = str(uuid4())
    access.register_request(job_id, body.upload_id, user["id"], mode)

    try:
        job = review_queue().enqueue(
            "services.worker.tasks.review_diff",
            text,
            mode=mode,
            upload_id=body.upload_id,
            job_id=job_id,
            job_timeout=120,
            result_ttl=3600,
            failure_ttl=3600,
        )
    except RedisError:
        raise HTTPException(
            status_code=503,
            detail="Review queue is unavailable.",
        )

    return {"job_id": job.id, "status": "queued", "mode": mode}


@app.get("/reviews/{job_id}")
def get_review(job_id: str, user: dict = Depends(current_user)):
    from uuid import UUID
    import psycopg
    from services.api.app import review_store

    try:
        normalized_id = str(UUID(job_id))
    except ValueError:
        raise HTTPException(status_code=422, detail="Invalid job ID.")

    access.require_review(normalized_id, user["id"])

    try:
        saved = review_store.get_completed(normalized_id)
    except psycopg.Error:
        raise HTTPException(
            status_code=503,
            detail="Review history database is unavailable.",
        )

    if saved:
        return {
            "job_id": str(saved["job_id"]),
            "status": "finished",
            "result": saved["result"],
        }

    from redis.exceptions import RedisError
    from rq.exceptions import NoSuchJobError
    from rq.job import Job
    from rq.serializers import JSONSerializer
    from services.api.app.job_queue import connection

    try:
        job = Job.fetch(
            job_id,
            connection=connection(),
            serializer=JSONSerializer,
        )
        if job.origin != "reviews":
            raise HTTPException(status_code=404, detail="Review not found.")

        status = job.get_status()
        response = {
            "job_id": job.id,
            "status": getattr(status, "value", status),
        }
        if job.is_finished:
            response["result"] = job.return_value()
        elif job.is_failed:
            response["error"] = "Review failed. Check worker logs."
        return response
    except NoSuchJobError:
        raise HTTPException(status_code=404, detail="Review not found.")
    except RedisError:
        raise HTTPException(
            status_code=503,
            detail="Review queue is unavailable.",
        )


from fastapi import Request
from fastapi.responses import StreamingResponse


@app.get("/reviews/{job_id}/events")
async def review_events(job_id: str, request: Request, user: dict = Depends(current_user)):
    import asyncio
    import json

    # Return normal HTTP errors before starting the event stream.
    initial = await asyncio.to_thread(get_review, job_id, user)

    def event(name, data):
        return f"event: {name}\ndata: {json.dumps(data)}\n\n"

    async def events():
        current = initial
        for attempt in range(180):
            if await request.is_disconnected():
                return

            if attempt:
                try:
                    current = await asyncio.to_thread(get_review, job_id, user)
                except HTTPException as error:
                    yield event("review_error", {"message": str(error.detail)})
                    return

            yield event("status", {
                "job_id": job_id,
                "status": current["status"],
            })

            if current["status"] == "finished":
                yield event("complete", current["result"])
                return

            if current["status"] in {"failed", "stopped", "canceled"}:
                yield event("review_error", {
                    "message": current.get("error", "Review did not complete.")
                })
                return

            await asyncio.sleep(1)

        yield event("review_error", {
            "message": "Progress stream timed out. The job may still be running."
        })

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


from fastapi import Query


@app.get("/history")
def review_history(limit: int = Query(default=20, ge=1, le=50), user: dict = Depends(current_user)):
    import psycopg
    from services.api.app.review_store import list_completed

    try:
        return {"reviews": access.list_history(user["id"], limit)}
    except psycopg.Error:
        raise HTTPException(
            status_code=503,
            detail="Review history database is unavailable.",
        )

from services.api.app.feedback import router as feedback_router
app.include_router(feedback_router)


from services.api.app.github_import import router as github_router
app.include_router(github_router)


from services.api.app.auth import router as auth_router
app.include_router(auth_router)


from services.api.app.usage import router as usage_router
app.include_router(usage_router)
