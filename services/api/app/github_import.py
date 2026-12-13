from fastapi import Depends
from services.api.app.auth import current_user
from services.api.app import access

import re
from uuid import uuid4

import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from services.api.app.diff_parser import parse_diff

router = APIRouter()

PR_URL = re.compile(
    r"https://github\.com/"
    r"([A-Za-z0-9_.-]{1,100})/"
    r"([A-Za-z0-9_.-]{1,100})/"
    r"pull/([1-9][0-9]{0,9})/?"
)
MAX_BYTES = 40_000


class GitHubImportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    url: str = Field(min_length=1, max_length=500)


def parse_pr_url(url: str) -> tuple[str, str, str]:
    match = PR_URL.fullmatch(url.strip())
    if not match:
        raise ValueError(
            "Use a public PR URL: https://github.com/OWNER/REPO/pull/123"
        )

    owner, repo, number = match.groups()
    if owner in {".", ".."} or repo in {".", ".."}:
        raise ValueError("Invalid repository path.")

    return owner, repo, number


def fetch_diff(owner: str, repo: str, number: str) -> bytes:
    endpoint = (
        f"https://api.github.com/repos/{owner}/{repo}/pulls/{number}"
    )
    headers = {
        "Accept": "application/vnd.github.diff",
        "User-Agent": "ReviewForge",
    }

    try:
        with httpx.Client(
            timeout=15.0,
            follow_redirects=False,
        ) as client:
            with client.stream("GET", endpoint, headers=headers) as response:
                if response.status_code == 404:
                    raise HTTPException(
                        404, "Public pull request not found."
                    )
                if response.status_code in {403, 429}:
                    raise HTTPException(
                        503, "GitHub access is limited. Try again later."
                    )
                if response.status_code != 200:
                    raise HTTPException(
                        502, "GitHub could not return the PR diff."
                    )

                contents = bytearray()
                for chunk in response.iter_bytes(chunk_size=8192):
                    contents.extend(chunk)
                    if len(contents) > MAX_BYTES:
                        raise HTTPException(
                            413,
                            "This PR exceeds the 40 KB AI review limit.",
                        )

                return bytes(contents)
    except httpx.HTTPError as error:
        raise HTTPException(
            502, "Could not connect to GitHub."
        ) from error


@router.post("/imports/github", status_code=201)
def import_github_pr(body: GitHubImportRequest, user: dict = Depends(current_user)):
    from services.api.app import main

    try:
        owner, repo, number = parse_pr_url(body.url)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error

    contents = fetch_diff(owner, repo, number)

    try:
        text = contents.decode("utf-8")
        if "\x00" in text:
            raise ValueError("Binary content is not supported.")
        changes = parse_diff(text)
    except (UnicodeError, ValueError) as error:
        raise HTTPException(
            422, "The PR does not contain a supported text diff."
        ) from error

    upload_id = uuid4().hex
    main.UPLOADS.mkdir(parents=True, exist_ok=True)
    (main.UPLOADS / f"{upload_id}.diff").write_bytes(contents)
    access.register_upload(upload_id, user["id"])

    return {
        "upload_id": upload_id,
        "filename": f"{repo}-pr-{number}.diff",
        "bytes_received": len(contents),
        "status": "uploaded",
        "source_url": (
            f"https://github.com/{owner}/{repo}/pull/{number}"
        ),
        "file_count": changes["file_count"],
    }
