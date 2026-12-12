import time

from services.api.app.diff_parser import parse_diff
from services.api.app.review_schema import validate_review


def perform_review(text, mode="mock"):
    started = time.perf_counter()
    changes = parse_diff(text)

    if mode == "mock":
        result = validate_review({
            "summary": "Mock run completed. No AI analysis was performed.",
            "findings": [],
        }, changes)
        usage = {"input_tokens": 0, "output_tokens": 0}
        model = None
    elif mode == "gemini":
        from services.api.app.llm import generate_review
        result, usage, model = generate_review(text, changes)
    else:
        raise ValueError("Unsupported review mode.")

    return {
        "mode": mode,
        "model": model,
        "files_processed": changes["file_count"],
        "changed_lines": changes["changed_lines"],
        "review": result.model_dump(),
        "usage": usage,
        "latency_seconds": round(time.perf_counter() - started, 3),
    }


def review_diff(text, mode="mock", upload_id=None):
    from rq import get_current_job
    from services.api.app import review_store

    job = get_current_job()

    # Direct unit tests and evaluations do not require PostgreSQL.
    if job is None:
        return perform_review(text, mode=mode)

    previous = review_store.get_completed(job.id)
    if previous:
        return previous["result"]

    result = perform_review(text, mode=mode)
    review_store.save_completed(
        job.id,
        upload_id or "legacy-upload",
        result,
    )
    return result
