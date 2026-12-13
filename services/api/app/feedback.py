from fastapi import Depends
from services.api.app.auth import current_user
from services.api.app import access

from uuid import UUID

import psycopg
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from services.api.app.review_store import save_feedback

router = APIRouter()


class FeedbackRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    finding_index: int = Field(ge=0)
    helpful: bool
    comment: str = Field(default="", max_length=1000)


@router.post("/reviews/{job_id}/feedback")
def submit_feedback(job_id: UUID, body: FeedbackRequest, user: dict = Depends(current_user)):
    access.require_review(str(job_id), user["id"])
    try:
        save_feedback(
            str(job_id),
            body.finding_index,
            body.helpful,
            body.comment,
        )
    except LookupError:
        raise HTTPException(status_code=404, detail="Completed review not found.")
    except ValueError:
        raise HTTPException(status_code=422, detail="Finding index is out of range.")
    except psycopg.Error:
        raise HTTPException(status_code=503, detail="Feedback database unavailable.")

    return {
        "saved": True,
        "finding_index": body.finding_index,
        "helpful": body.helpful,
    }
