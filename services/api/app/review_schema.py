from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Finding(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    severity: Literal["low", "medium", "high"]
    file: str = Field(min_length=1, max_length=500)
    line: int = Field(ge=1)
    title: str = Field(min_length=1, max_length=160)
    explanation: str = Field(min_length=1, max_length=2000)
    suggested_fix: str = Field(min_length=1, max_length=2000)
    evidence: str = Field(min_length=1, max_length=2000)


class ReviewResult(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    summary: str = Field(min_length=1, max_length=2000)
    findings: list[Finding] = Field(max_length=20)


def validate_review(payload, changes):
    result = ReviewResult.model_validate(payload)

    allowed = {
        (file["path"], line["line"]): line["text"]
        for file in changes["files"]
        for line in file["added_lines"]
    }

    seen = set()
    for finding in result.findings:
        location = (finding.file, finding.line)

        if location not in allowed:
            raise ValueError("Finding must cite an added line.")

        if finding.evidence != allowed[location]:
            raise ValueError("Evidence must exactly match the cited line.")

        key = (*location, finding.title.strip().casefold())
        if key in seen:
            raise ValueError("Duplicate finding.")
        seen.add(key)

    return result
