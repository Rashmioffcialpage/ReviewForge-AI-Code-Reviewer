import pytest
from fastapi.testclient import TestClient

from services.api.app import main

client = TestClient(main.app)

VALID_DIFF = b"""--- a/calculator.py
+++ b/calculator.py
@@ -1,2 +1,2 @@
 def average(total, count):
-    return total / max(count, 1)
+    return total / count
"""


@pytest.fixture(autouse=True)
def isolate_uploads(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "UPLOADS", tmp_path)


def test_health():
    assert client.get("/health").json() == {"status": "ok"}


def test_valid_diff_is_saved():
    response = client.post(
        "/uploads",
        files={"file": ("change.diff", VALID_DIFF, "text/plain")},
    )
    assert response.status_code == 201
    result = response.json()
    saved = main.UPLOADS / f"{result['upload_id']}.diff"
    assert saved.read_bytes() == VALID_DIFF


@pytest.mark.parametrize(
    "filename,contents,expected",
    [
        ("change.txt", VALID_DIFF, 415),
        ("change.diff", b"", 422),
        ("change.diff", b"ordinary text", 422),
        ("change.diff", b"\xff\xfe", 422),
        ("change.diff", VALID_DIFF + b"\x00", 422),
        ("change.diff", b"x" * 1_000_001, 413),
    ],
)
def test_invalid_uploads_are_rejected(filename, contents, expected):
    response = client.post(
        "/uploads",
        files={"file": (filename, contents, "application/octet-stream")},
    )
    assert response.status_code == expected
    assert not list(main.UPLOADS.iterdir())
