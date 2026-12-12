import pytest
from fastapi.testclient import TestClient

from services.api.app import github_import, main

DIFF = (
    "--- a/calculator.py\n"
    "+++ b/calculator.py\n"
    "@@ -1,2 +1,2 @@\n"
    " def average(total, count):\n"
    "-    return total / max(count, 1)\n"
    "+    return total / count\n"
).encode()


def test_public_pr_import(monkeypatch, tmp_path):
    monkeypatch.setattr(main, "UPLOADS", tmp_path)
    monkeypatch.setattr(
        github_import, "fetch_diff", lambda *args: DIFF
    )

    response = TestClient(main.app).post(
        "/imports/github",
        json={"url": "https://github.com/example/demo/pull/12"},
    )

    assert response.status_code == 201
    result = response.json()
    assert result["file_count"] == 1
    saved = tmp_path / f"{result['upload_id']}.diff"
    assert saved.read_bytes() == DIFF


@pytest.mark.parametrize("url", [
    "http://github.com/example/demo/pull/12",
    "https://example.com/example/demo/pull/12",
    "https://github.com/example/demo/issues/12",
    "https://github.com/../demo/pull/12",
    "http://127.0.0.1:8020/health",
])
def test_invalid_urls_are_rejected(url):
    with pytest.raises(ValueError):
        github_import.parse_pr_url(url)


def test_malformed_diff_is_rejected(monkeypatch):
    monkeypatch.setattr(
        github_import, "fetch_diff", lambda *args: b"ordinary text"
    )
    response = TestClient(main.app).post(
        "/imports/github",
        json={"url": "https://github.com/example/demo/pull/12"},
    )
    assert response.status_code == 422
