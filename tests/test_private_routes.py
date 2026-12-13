import pytest
from fastapi.testclient import TestClient

from services.api.app.main import app

JOB = "11111111-1111-4111-8111-111111111111"
UPLOAD = "a" * 32


@pytest.mark.parametrize("path", [
    "/history",
    f"/reviews/{JOB}",
    f"/reviews/{JOB}/events",
    f"/uploads/{UPLOAD}/changes",
])
def test_signed_out_reads_are_blocked(path):
    with TestClient(app) as client:
        assert client.get(path).status_code == 401


@pytest.mark.parametrize("path,payload", [
    ("/reviews", {"upload_id": UPLOAD}),
    ("/imports/github", {"url": "https://github.com/example/demo/pull/1"}),
    (f"/reviews/{JOB}/feedback", {"finding_index": 0, "helpful": True}),
])
def test_signed_out_writes_are_blocked(path, payload):
    with TestClient(app) as client:
        assert client.post(path, json=payload).status_code == 401


def test_signed_out_upload_is_blocked():
    with TestClient(app) as client:
        response = client.post(
            "/uploads",
            files={"file": ("change.diff", b"example", "text/plain")},
        )
    assert response.status_code == 401
