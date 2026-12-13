"""Exercise the Docker stack without making Gemini requests."""

import http.cookiejar
import json
from pathlib import Path
import secrets
import subprocess
import time
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
BASE = "http://localhost:3002"
COMPOSE = [
    "docker", "compose", "-p", "reviewforge-demo",
    "-f", str(ROOT / "compose.yaml"),
]
email = f"smoke-{secrets.token_hex(8)}@example.test"
password = secrets.token_urlsafe(24)
cookies = http.cookiejar.CookieJar()
client = urllib.request.build_opener(
    urllib.request.HTTPCookieProcessor(cookies)
)


def database(code, values):
    result = subprocess.run(
        COMPOSE + ["exec", "-T", "api", "python", "-c", code],
        input=json.dumps(values), text=True,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        cwd=ROOT,
    )
    if result.returncode:
        raise RuntimeError("Temporary account database operation failed.")


def request(path, method="GET", body=None, content_type=None, origin=BASE):
    headers = {}
    if method == "POST":
        headers["Origin"] = origin
    if content_type:
        headers["Content-Type"] = content_type
    req = urllib.request.Request(
        BASE + path, data=body, headers=headers, method=method
    )
    try:
        response = client.open(req, timeout=15)
    except urllib.error.HTTPError as error:
        response = error
    with response:
        return response.status, response.read()


def read_json(path, **kwargs):
    status, body = request(path, **kwargs)
    return status, json.loads(body)


def run():
    deadline = time.monotonic() + 120
    while True:
        try:
            status, _ = request("/login")
            if status == 200:
                break
        except OSError:
            pass
        if time.monotonic() >= deadline:
            raise RuntimeError("Frontend did not become ready.")
        time.sleep(1)

    database("""
import json, sys
from uuid import uuid4
from services.api.app.passwords import hash_password
from services.api.app.review_store import connection
email, password = json.load(sys.stdin)
with connection() as conn:
    conn.execute(
        "INSERT INTO app_users (id, email, password_hash) VALUES (%s, %s, %s)",
        (uuid4(), email, hash_password(password)),
    )
""", [email, password])

    status, _ = request("/api/backend/history")
    assert status == 401, "Anonymous history access was not rejected."

    status, _ = request(
        "/api/auth/logout", method="POST", origin="https://example.com"
    )
    assert status == 403, "Foreign origin was not rejected."

    status, _ = read_json(
        "/api/auth/login", method="POST",
        body=json.dumps({"email": email, "password": password}).encode(),
        content_type="application/json",
    )
    assert status == 200, f"Login failed: HTTP {status}"
    session = next(
        cookie.value for cookie in cookies
        if cookie.name == "reviewforge_session"
    )
    print("PASS — Login, anonymous protection, and origin protection")

    boundary = "ReviewForge" + secrets.token_hex(12)
    diff = (ROOT / "evals/cases/division_by_zero.diff").read_bytes()
    upload = (
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="file"; filename="change.diff"\r\n'
        "Content-Type: text/plain\r\n\r\n"
    ).encode() + diff + f"\r\n--{boundary}--\r\n".encode()

    status, data = read_json(
        "/api/backend/uploads", method="POST", body=upload,
        content_type=f"multipart/form-data; boundary={boundary}",
    )
    assert status == 201, f"Upload failed: HTTP {status}"

    status, queued = read_json(
        "/api/backend/reviews", method="POST",
        body=json.dumps({"upload_id": data["upload_id"]}).encode(),
        content_type="application/json",
    )
    assert status == 202, f"Submission failed: HTTP {status}"
    assert queued["mode"] == "mock", "Smoke test requires mock mode."
    job_id = queued["job_id"]

    deadline = time.monotonic() + 90
    while True:
        status, completed = read_json(f"/api/backend/reviews/{job_id}")
        assert status == 200, f"Review lookup failed: HTTP {status}"
        state = completed["status"]
        assert state not in {"failed", "stopped", "canceled"}, state
        if state == "finished":
            break
        if time.monotonic() >= deadline:
            raise RuntimeError("Mock review did not complete.")
        time.sleep(1)

    result = completed["result"]
    assert result["mode"] == "mock"
    assert result["review"]["findings"] == []
    assert result["files_processed"] == 1
    print("PASS — Upload, queue, worker, and completed mock review")

    status, history = read_json("/api/backend/history")
    assert status == 200
    assert job_id in {row["job_id"] for row in history["reviews"]}

    status, html = request(f"/history/{job_id}")
    assert status == 200
    assert b"Mock run completed." in html
    print("PASS — Saved history and rendered review details")

    status, _ = request("/api/auth/logout", method="POST")
    assert status == 200
    assert not any(
        cookie.name == "reviewforge_session" for cookie in cookies
    ), "Session cookie was not cleared."

    # Replay the old cookie to verify database revocation as well.
    req = urllib.request.Request(
        BASE + "/api/backend/history",
        headers={"Cookie": f"reviewforge_session={session}"},
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as response:
            status = response.status
    except urllib.error.HTTPError as error:
        status = error.code
        error.close()
    assert status == 401, "Logged-out session remained usable."
    print("PASS — Logout clears the cookie and revokes the session")


if __name__ == "__main__":
    try:
        run()
    finally:
        database("""
import json, sys
from services.api.app.review_store import connection
email = json.load(sys.stdin)
with connection() as conn:
    user = conn.execute(
        "SELECT id FROM app_users WHERE email = %s", (email,)
    ).fetchone()
    if user:
        user_id = user["id"]
        rows = conn.execute(
            "SELECT upload_id FROM uploads WHERE user_id = %s", (user_id,)
        ).fetchall()
        conn.execute("DELETE FROM reviews WHERE user_id = %s", (user_id,))
        conn.execute("DELETE FROM review_requests WHERE user_id = %s", (user_id,))
        conn.execute("DELETE FROM uploads WHERE user_id = %s", (user_id,))
        conn.execute("DELETE FROM app_users WHERE id = %s", (user_id,))
        from pathlib import Path
        for row in rows:
            (Path("/app/storage/uploads") / (row["upload_id"] + ".diff")).unlink(
                missing_ok=True
            )
""", email)
        print("Temporary account and database records removed.")
