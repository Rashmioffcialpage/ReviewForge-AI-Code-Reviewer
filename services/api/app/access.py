from contextlib import contextmanager

import psycopg
from fastapi import HTTPException

from services.api.app.review_store import connection


@contextmanager
def database():
    try:
        with connection() as conn:
            yield conn
    except psycopg.Error:
        raise HTTPException(503, "Review database is unavailable.")


def register_upload(upload_id, user_id):
    with database() as conn:
        conn.execute(
            "INSERT INTO uploads (upload_id, user_id) VALUES (%s, %s)",
            (upload_id, user_id),
        )


def require_upload(upload_id, user_id):
    with database() as conn:
        row = conn.execute(
            """
            SELECT upload_id FROM uploads
            WHERE upload_id = %s AND user_id = %s
            """,
            (upload_id, user_id),
        ).fetchone()
    if row is None:
        raise HTTPException(404, "Upload not found.")


def register_request(job_id, upload_id, user_id, mode):
    with database() as conn:
        row = conn.execute(
            """
            INSERT INTO review_requests (job_id, upload_id, user_id, mode)
            SELECT %s, upload_id, user_id, %s FROM uploads
            WHERE upload_id = %s AND user_id = %s
            RETURNING job_id
            """,
            (job_id, mode, upload_id, user_id),
        ).fetchone()
    if row is None:
        raise HTTPException(404, "Upload not found.")


def require_review(job_id, user_id):
    with database() as conn:
        row = conn.execute(
            """
            SELECT job_id FROM reviews
            WHERE job_id = %s AND user_id = %s
            UNION ALL
            SELECT job_id FROM review_requests
            WHERE job_id = %s AND user_id = %s
            LIMIT 1
            """,
            (job_id, user_id, job_id, user_id),
        ).fetchone()
    if row is None:
        raise HTTPException(404, "Review not found.")


def list_history(user_id, limit):
    with database() as conn:
        return conn.execute(
            """
            SELECT job_id, upload_id, mode, model,
                   input_tokens, output_tokens, created_at,
                   result->'review'->>'summary' AS summary
            FROM reviews
            WHERE status = 'finished' AND user_id = %s
            ORDER BY created_at DESC, job_id
            LIMIT %s
            """,
            (user_id, limit),
        ).fetchall()
