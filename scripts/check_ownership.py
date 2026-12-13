import sys
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient
from services.api.app import access, main, review_store
from services.api.app.auth import current_user

DIFF = (
    "--- a/calculator.py\n"
    "+++ b/calculator.py\n"
    "@@ -1,2 +1,2 @@\n"
    " def average(total, count):\n"
    "-    return total / max(count, 1)\n"
    "+    return total / count\n"
).encode()


def run():
    owner = {"id": uuid4(), "email": f"{uuid4().hex}@example.test"}
    other = {"id": uuid4(), "email": f"{uuid4().hex}@example.test"}
    selected = owner
    previous = main.app.dependency_overrides.copy()

    try:
        with review_store.connection() as conn:
            with conn.transaction(force_rollback=True):
                @contextmanager
                def shared_connection():
                    yield conn

                for user in (owner, other):
                    conn.execute(
                        """
                        INSERT INTO app_users (id, email, password_hash)
                        VALUES (%s, %s, %s)
                        """,
                        (user["id"], user["email"], "disabled-test-account"),
                    )

                main.app.dependency_overrides[current_user] = lambda: selected

                with (
                    TemporaryDirectory() as directory,
                    patch.object(main, "UPLOADS", Path(directory)),
                    patch.object(access, "connection", shared_connection),
                    patch.object(review_store, "connection", shared_connection),
                    TestClient(main.app) as client,
                ):
                    response = client.post(
                        "/uploads",
                        files={"file": ("change.diff", DIFF, "text/plain")},
                    )
                    assert response.status_code == 201, response.text
                    upload_id = response.json()["upload_id"]

                    response = client.get(f"/uploads/{upload_id}/changes")
                    assert response.status_code == 200, response.text
                    print("PASS — Owner can access their upload")

                    job_id = str(uuid4())
                    access.register_request(
                        job_id, upload_id, owner["id"], "mock"
                    )

                    selected = other
                    assert client.get(
                        f"/uploads/{upload_id}/changes"
                    ).status_code == 404
                    assert client.post(
                        "/reviews", json={"upload_id": upload_id}
                    ).status_code == 404
                    assert client.get(
                        f"/reviews/{job_id}"
                    ).status_code == 404
                    assert client.get(
                        f"/reviews/{job_id}/events"
                    ).status_code == 404
                    print("PASS — Other user cannot access upload or queued review")

                    result = {
                        "mode": "mock",
                        "model": None,
                        "files_processed": 1,
                        "changed_lines": 2,
                        "review": {
                            "summary": "Ownership test fixture.",
                            "findings": [{
                                "severity": "high",
                                "file": "calculator.py",
                                "line": 2,
                                "title": "Test finding",
                                "explanation": "Ownership test only.",
                                "suggested_fix": "Test fixture only.",
                                "evidence": "    return total / count",
                            }],
                        },
                        "usage": {"input_tokens": 0, "output_tokens": 0},
                    }
                    review_store.save_completed(job_id, upload_id, result)

                    selected = owner
                    response = client.get(f"/reviews/{job_id}")
                    assert response.status_code == 200, response.text
                    assert response.json()["result"] == result

                    history = client.get("/history")
                    assert history.status_code == 200, history.text
                    assert job_id in {
                        row["job_id"] for row in history.json()["reviews"]
                    }

                    response = client.post(
                        f"/reviews/{job_id}/feedback",
                        json={"finding_index": 0, "helpful": True},
                    )
                    assert response.status_code == 200, response.text
                    print("PASS — Owner can read saved review and submit feedback")

                    selected = other
                    assert client.get(
                        f"/reviews/{job_id}"
                    ).status_code == 404
                    assert client.get(
                        f"/reviews/{job_id}/events"
                    ).status_code == 404
                    assert client.post(
                        f"/reviews/{job_id}/feedback",
                        json={"finding_index": 0, "helpful": False},
                    ).status_code == 404

                    history = client.get("/history")
                    assert history.status_code == 200, history.text
                    assert job_id not in {
                        row["job_id"] for row in history.json()["reviews"]
                    }
                    print("PASS — Other user cannot read, stream, or rate saved review")
                    print("PASS — History excludes another user's review")

        print("Test data rolled back. No Gemini request was made.")
    finally:
        main.app.dependency_overrides.clear()
        main.app.dependency_overrides.update(previous)


if __name__ == "__main__":
    run()
