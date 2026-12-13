

import pytest

@pytest.fixture(autouse=True)
def authenticated_legacy_route_tests(request, monkeypatch):
    # Existing parser/format tests use a fake account and no database.
    # Authentication tests below do not use this override.
    names = {
        "test_api.py", "test_events.py",
        "test_feedback.py", "test_github_import.py",
    }
    if request.node.path.name not in names:
        yield
        return

    from services.api.app.main import app
    from services.api.app.auth import current_user
    from services.api.app import access

    previous = app.dependency_overrides.copy()
    app.dependency_overrides[current_user] = lambda: {
        "id": "11111111-1111-4111-8111-111111111111",
        "email": "test@example.com",
    }
    monkeypatch.setattr(access, "register_upload", lambda *args: None)
    monkeypatch.setattr(access, "require_review", lambda *args: None)
    try:
        yield
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)
