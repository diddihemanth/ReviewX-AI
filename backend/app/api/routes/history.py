"""Review history and comparison routes."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.schemas.review import ReviewComparisonResponse, ReviewHistoryResponse
from app.services.review_service import compare_reviews, list_review_history

router = APIRouter(prefix="/reviews", tags=["history"])


@router.get("/history", response_model=ReviewHistoryResponse)
def get_history(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> ReviewHistoryResponse:
    items, total = list_review_history(db=db, limit=limit, offset=offset)
    return ReviewHistoryResponse(items=items, total=total)


@router.get("/compare", response_model=ReviewComparisonResponse)
def compare_two_reviews(
    left: str = Query(..., min_length=1),
    right: str = Query(..., min_length=1),
    db: Session = Depends(get_db),
) -> ReviewComparisonResponse:
    comparison = compare_reviews(db=db, left_id=left, right_id=right)
    if comparison is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="One or both review IDs were not found.",
        )
    return comparison
