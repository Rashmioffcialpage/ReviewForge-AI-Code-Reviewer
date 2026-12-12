from fastapi.testclient import TestClient

from services.api.app import feedback, main

client = TestClient(main.app)
JOB = "11111111-1111-4111-8111-111111111111"


def test_feedback_is_saved(monkeypatch):
    calls = []
    monkeypatch.setattr(
        feedback, "save_feedback", lambda *args: calls.append(args)
    )
    response = client.post(
        f"/reviews/{JOB}/feedback",
        json={"finding_index": 0, "helpful": True},
    )
    assert response.status_code == 200
    assert response.json()["saved"] is True
    assert calls == [(JOB, 0, True, "")]


def test_feedback_rejects_string_boolean():
    response = client.post(
        f"/reviews/{JOB}/feedback",
        json={"finding_index": 0, "helpful": "yes"},
    )
    assert response.status_code == 422


def test_unknown_review_is_rejected(monkeypatch):
    def missing(*args):
        raise LookupError()

    monkeypatch.setattr(feedback, "save_feedback", missing)
    response = client.post(
        f"/reviews/{JOB}/feedback",
        json={"finding_index": 0, "helpful": True},
    )
    assert response.status_code == 404


def test_invalid_finding_is_rejected(monkeypatch):
    def invalid(*args):
        raise ValueError()

    monkeypatch.setattr(feedback, "save_feedback", invalid)
    response = client.post(
        f"/reviews/{JOB}/feedback",
        json={"finding_index": 99, "helpful": False},
    )
    assert response.status_code == 422
