import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi import HTTPException
from services.api.app.access import DAILY_LIMITS, register_request
from services.api.app.review_store import connection

user_id = uuid4()
upload_id = uuid4().hex


def reserve(_):
    try:
        register_request(str(uuid4()), upload_id, user_id, "gemini")
        return "accepted"
    except HTTPException as error:
        if error.status_code == 429:
            return "blocked"
        raise


try:
    with connection() as conn:
        conn.execute(
            """
            INSERT INTO app_users (id, email, password_hash)
            VALUES (%s, %s, %s)
            """,
            (user_id, f"{user_id}@example.test", "disabled-test-account"),
        )
        conn.execute(
            "INSERT INTO uploads (upload_id, user_id) VALUES (%s, %s)",
            (upload_id, user_id),
        )

    limit = DAILY_LIMITS["gemini"]
    with ThreadPoolExecutor(max_workers=4) as executor:
        outcomes = list(executor.map(reserve, range(limit * 2)))

    assert outcomes.count("accepted") == limit, outcomes
    assert outcomes.count("blocked") == limit, outcomes
    print(f"PASS — Exactly {limit} concurrent submissions accepted")
    print(f"PASS — Remaining {limit} submissions blocked with HTTP 429")
finally:
    with connection() as conn:
        conn.execute(
            "DELETE FROM review_requests WHERE user_id = %s", (user_id,)
        )
        conn.execute("DELETE FROM uploads WHERE user_id = %s", (user_id,))
        conn.execute("DELETE FROM app_users WHERE id = %s", (user_id,))

print("Temporary quota-test data removed. No Gemini requests were made.")
