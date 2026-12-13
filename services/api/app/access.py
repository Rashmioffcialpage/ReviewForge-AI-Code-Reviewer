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


DAILY_LIMITS = {"gemini": 10, "mock": 50}


def register_request(job_id, upload_id, user_id, mode):
    if mode not in DAILY_LIMITS:
        raise HTTPException(422, "Unsupported review mode.")

    with database() as conn:
        # Serialize reservations for the same user across API processes.
        user = conn.execute(
            "SELECT id FROM app_users WHERE id = %s FOR UPDATE",
            (user_id,),
        ).fetchone()
        if user is None:
            raise HTTPException(401, "Please sign in.")

        upload = conn.execute(
            "SELECT upload_id FROM uploads WHERE upload_id = %s AND user_id = %s",
            (upload_id, user_id),
        ).fetchone()
        if upload is None:
            raise HTTPException(404, "Upload not found.")

        window = conn.execute(
            """
            SELECT date_trunc('day', clock_timestamp() AT TIME ZONE 'UTC')
                   AT TIME ZONE 'UTC' AS start
            """
        ).fetchone()["start"]

        used = conn.execute(
            """
            SELECT COUNT(*) AS total FROM review_requests
            WHERE user_id = %s AND mode = %s
              AND created_at >= %s
              AND created_at < %s + INTERVAL '24 hours'
            """,
            (user_id, mode, window, window),
        ).fetchone()["total"]

        if used >= DAILY_LIMITS[mode]:
            raise HTTPException(
                429,
                f"Daily {mode} review limit reached. Resets at midnight UTC.",
            )

        conn.execute(
            """
            INSERT INTO review_requests
                (job_id, upload_id, user_id, mode, created_at)
            VALUES (%s, %s, %s, %s, clock_timestamp())
            """,
            (job_id, upload_id, user_id, mode),
        )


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
