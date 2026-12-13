import os
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

ROOT = Path(__file__).resolve().parents[3]


def connection():
    load_dotenv(ROOT / ".env", override=True)
    url = os.getenv("DATABASE_URL", "").strip()
    if not url:
        raise ValueError("DATABASE_URL is not configured.")
    return psycopg.connect(
        url,
        row_factory=dict_row,
        connect_timeout=3,
        options="-c statement_timeout=5000",
    )


def get_completed(job_id):
    with connection() as conn:
        return conn.execute(
            """
            SELECT job_id, status, result
            FROM reviews
            WHERE job_id = %s AND status = 'finished'
            """,
            (job_id,),
        ).fetchone()


def save_completed(job_id, upload_id, result):
    usage = result["usage"]
    with connection() as conn:
        conn.execute(
            """
            INSERT INTO reviews (
                job_id, upload_id, status, mode, model, result,
                input_tokens, output_tokens, user_id
            )
            VALUES (%s, %s, 'finished', %s, %s, %s, %s, %s,
                    (SELECT user_id FROM review_requests WHERE job_id = %s))
            ON CONFLICT (job_id) DO NOTHING
            """,
            (
                job_id,
                upload_id,
                result["mode"],
                result.get("model"),
                Jsonb(result),
                usage.get("input_tokens"),
                usage.get("output_tokens"),
                job_id,
            ),
        )


def list_completed(limit=20):
    with connection() as conn:
        return conn.execute(
            """
            SELECT job_id, upload_id, mode, model,
                   input_tokens, output_tokens, created_at,
                   result->'review'->>'summary' AS summary
            FROM reviews
            WHERE status = 'finished'
            ORDER BY created_at DESC, job_id
            LIMIT %s
            """,
            (limit,),
        ).fetchall()


def save_feedback(job_id, finding_index, helpful, comment):
    with connection() as conn:
        review = conn.execute(
            """
            SELECT result FROM reviews
            WHERE job_id = %s AND status = 'finished'
            FOR UPDATE
            """,
            (job_id,),
        ).fetchone()

        if review is None:
            raise LookupError("Completed review not found.")

        findings = review["result"]["review"]["findings"]
        if not 0 <= finding_index < len(findings):
            raise ValueError("Finding index is out of range.")

        conn.execute(
            """
            INSERT INTO feedback (job_id, finding_index, helpful, comment)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (job_id, finding_index)
            DO UPDATE SET
                helpful = EXCLUDED.helpful,
                comment = EXCLUDED.comment,
                created_at = NOW()
            """,
            (job_id, finding_index, helpful, comment),
        )
