"""Evaluate a small development set; live mode calls Gemini."""

from pathlib import Path
import argparse
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from services.worker.tasks import review_diff


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["mock", "gemini"], default="mock")
    args = parser.parse_args()

    cases = json.loads((ROOT / "evals/cases.json").read_text())
    rows = []

    for case in cases:
        print(f"Evaluating {case['id']}...", flush=True)
        text = (ROOT / "evals/cases" / case["diff"]).read_text()

        row = {
            "id": case["id"],
            "reference": case["reference"],
            "mode": args.mode,
        }

        try:
            result = review_diff(text, mode=args.mode)
            findings = result["review"]["findings"]
            expected = case["expected_location"]

            # The worker already enforces schema and citation validation.
            row.update({
                "schema_and_citations_valid": True,
                "finding_count": len(findings),
                "result": result,
                "expected_behavior_match": None,
            })

            if args.mode == "gemini":
                if expected is None:
                    match = len(findings) == 0
                else:
                    match = any(
                        finding["file"] == expected["file"]
                        and finding["line"] == expected["line"]
                        for finding in findings
                    )
                row["expected_behavior_match"] = match

            print(
                "PASS — Schema/citations; quality scoring skipped in mock mode"
                if args.mode == "mock"
                else f"Expected behavior match: {row['expected_behavior_match']}"
            )

        except Exception as error:
            # Avoid saving provider exception text that may contain request data.
            row.update({
                "schema_and_citations_valid": False,
                "error_type": type(error).__name__,
                "expected_behavior_match": None,
            })
            print(f"ERROR — {type(error).__name__}; inspect locally.")

        rows.append(row)

    errors = sum("error_type" in row for row in rows)
    summary = {
        "mode": args.mode,
        "cases": len(rows),
        "successful_schema_and_citation_checks": sum(
            row["schema_and_citations_valid"] for row in rows
        ),
        "operational_or_validation_errors": errors,
        "expected_behavior_matches": (
            sum(row.get("expected_behavior_match") is True for row in rows)
            if args.mode == "gemini" else None
        ),
        "semantic_correctness_review": (
            "pending_manual_review"
            if args.mode == "gemini" else "not_applicable_to_mock"
        ),
    }

    directory = ROOT / "storage/evaluations"
    directory.mkdir(parents=True, exist_ok=True)
    destination = directory / f"{args.mode}_evaluation.json"
    destination.write_text(
        json.dumps({"summary": summary, "cases": rows}, indent=2) + "\n"
    )

    print("\nEVALUATION SUMMARY")
    print(json.dumps(summary, indent=2))
    print(f"Saved: {destination.relative_to(ROOT)}")
    print("Location matches do not establish semantic correctness.")

    failed_behavior = (
        args.mode == "gemini"
        and any(row.get("expected_behavior_match") is not True for row in rows)
    )
    if errors or failed_behavior:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
