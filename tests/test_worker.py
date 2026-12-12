from services.worker.tasks import review_diff


def test_mock_worker_returns_validated_result_without_ai():
    diff = """--- a/example.py
+++ b/example.py
@@ -1 +1 @@
-x = 1
+x = 2
"""
    result = review_diff(diff, mode="mock")
    assert result["mode"] == "mock"
    assert result["files_processed"] == 1
    assert result["review"]["findings"] == []
    assert result["usage"]["input_tokens"] == 0
