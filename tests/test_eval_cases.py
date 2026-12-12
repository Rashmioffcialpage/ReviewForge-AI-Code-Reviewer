from pathlib import Path
import json

import pytest

from services.api.app.diff_parser import parse_diff

ROOT = Path(__file__).resolve().parents[1]
CASES = json.loads((ROOT / "evals/cases.json").read_text())


@pytest.mark.parametrize("case", CASES, ids=lambda case: case["id"])
def test_evaluation_fixture_has_valid_diff_and_reference(case):
    text = (ROOT / "evals/cases" / case["diff"]).read_text()
    changes = parse_diff(text)
    assert changes["file_count"] > 0
    assert case["reference"].strip()

    expected = case["expected_location"]
    if expected:
        assert any(
            file["path"] == expected["file"]
            and line["line"] == expected["line"]
            for file in changes["files"]
            for line in file["added_lines"]
        )
