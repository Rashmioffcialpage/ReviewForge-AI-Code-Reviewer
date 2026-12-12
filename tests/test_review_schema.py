import pytest

from services.api.app.review_schema import validate_review

CHANGES = {
    "files": [{
        "path": "calculator.py",
        "added_lines": [{
            "line": 2,
            "text": "    return total / count",
        }],
    }],
}


def payload():
    return {
        "summary": "A possible arithmetic edge case needs review.",
        "findings": [{
            "severity": "medium",
            "file": "calculator.py",
            "line": 2,
            "title": "Possible division by zero",
            "explanation": "If count is zero, this expression raises an error.",
            "suggested_fix": "Define and handle the zero-count case.",
            "evidence": "    return total / count",
        }],
    }


def test_valid_citation_is_accepted():
    result = validate_review(payload(), CHANGES)
    assert result.findings[0].line == 2


@pytest.mark.parametrize("field,value", [
    ("file", "invented.py"),
    ("line", 99),
    ("line", "2"),
    ("severity", "critical"),
    ("evidence", "invented code"),
])
def test_invalid_findings_are_rejected(field, value):
    data = payload()
    data["findings"][0][field] = value
    with pytest.raises(ValueError):
        validate_review(data, CHANGES)


def test_extra_fields_are_rejected():
    data = payload()
    data["findings"][0]["confidence"] = 1.0
    with pytest.raises(ValueError):
        validate_review(data, CHANGES)


def test_duplicate_findings_are_rejected():
    data = payload()
    data["findings"].append(dict(data["findings"][0]))
    with pytest.raises(ValueError, match="Duplicate"):
        validate_review(data, CHANGES)


def test_no_findings_is_valid():
    result = validate_review({
        "summary": "No supported findings.",
        "findings": [],
    }, CHANGES)
    assert result.findings == []
