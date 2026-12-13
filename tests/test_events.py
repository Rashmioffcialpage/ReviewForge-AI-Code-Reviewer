from fastapi.testclient import TestClient

from services.api.app import main

client = TestClient(main.app)


def test_finished_review_stream(monkeypatch):
    result = {"mode": "mock", "review": {"summary": "Mock.", "findings": []}}
    monkeypatch.setattr(main, "get_review", lambda job_id, user: {
        "job_id": job_id,
        "status": "finished",
        "result": result,
    })

    response = client.get("/reviews/example/events")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert "event: status" in response.text
    assert "event: complete" in response.text
    assert '"mode": "mock"' in response.text


def test_failed_review_stream(monkeypatch):
    monkeypatch.setattr(main, "get_review", lambda job_id, user: {
        "job_id": job_id,
        "status": "failed",
        "error": "Review failed. Check worker logs.",
    })

    response = client.get("/reviews/example/events")
    assert "event: review_error" in response.text
    assert "event: complete" not in response.text
