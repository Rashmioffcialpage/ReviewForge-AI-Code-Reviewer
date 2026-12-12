import pytest

from services.api.app.diff_parser import parse_diff

DIFF = """--- a/calculator.py
+++ b/calculator.py
@@ -1,2 +1,2 @@
 def average(total, count):
-    return total / max(count, 1)
+    return total / count
"""


def test_added_line_has_correct_citation():
    result = parse_diff(DIFF)
    assert result["file_count"] == 1
    assert result["changed_lines"] == 2
    assert result["files"][0]["path"] == "calculator.py"
    assert result["files"][0]["added_lines"] == [
        {"line": 2, "text": "    return total / count"}
    ]


def test_incorrect_hunk_counts_are_rejected():
    broken = DIFF.replace("@@ -1,2 +1,2 @@", "@@ -1,8 +1,8 @@")
    with pytest.raises(ValueError, match="Malformed"):
        parse_diff(broken)


@pytest.mark.parametrize("path", [
    "../secret.py",
    "/etc/passwd",
    "src/../../secret.py",
])
def test_unsafe_paths_are_rejected(path):
    unsafe = DIFF.replace("a/calculator.py", path)
    unsafe = unsafe.replace("b/calculator.py", path)
    with pytest.raises(ValueError, match="file path"):
        parse_diff(unsafe)


def test_non_diff_is_rejected():
    with pytest.raises(ValueError, match="No file changes"):
        parse_diff("ordinary text\n")
