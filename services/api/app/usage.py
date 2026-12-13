from fastapi import APIRouter, Depends, Response

from services.api.app.access import DAILY_LIMITS, database
from services.api.app.auth import current_user

router = APIRouter(tags=["Usage"])


@router.get("/usage")
def usage(response: Response, user: dict = Depends(current_user)):
    with database() as conn:
        window = conn.execute(
            """
            SELECT date_trunc('day', clock_timestamp() AT TIME ZONE 'UTC')
                   AT TIME ZONE 'UTC' AS start
            """
        ).fetchone()["start"]

        counts = conn.execute(
            """
            SELECT mode, COUNT(*) AS total FROM review_requests
            WHERE user_id = %s
              AND created_at >= %s
              AND created_at < %s + INTERVAL '24 hours'
            GROUP BY mode
            """,
            (user["id"], window, window),
        ).fetchall()

        tokens = conn.execute(
            """
            SELECT COUNT(*) AS completed_reviews,
                   COALESCE(SUM(input_tokens), 0) AS reported_input_tokens,
                   COALESCE(SUM(output_tokens), 0) AS reported_output_tokens,
                   COUNT(*) FILTER (
                       WHERE input_tokens IS NULL OR output_tokens IS NULL
                   ) AS reviews_with_missing_usage
            FROM reviews
            WHERE user_id = %s AND status = 'finished'
            """,
            (user["id"],),
        ).fetchone()

    used = {row["mode"]: row["total"] for row in counts}
    response.headers["Cache-Control"] = "no-store"
    return {
        "quota_day_utc": window.date().isoformat(),
        "daily_submissions": {
            mode: {
                "limit": limit,
                "used": used.get(mode, 0),
                "remaining": max(0, limit - used.get(mode, 0)),
            }
            for mode, limit in DAILY_LIMITS.items()
        },
        "completed_review_usage_all_time": tokens,
        "note": (
            "Submission counts include reserved and failed requests. "
            "Token totals cover persisted completed results, not failed "
            "provider attempts or unreported retry usage."
        ),
    }
