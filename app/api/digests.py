from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from typing import List, Optional

from app.database.connection import get_db
from app.database import repository
from app.schemas.api_schemas import DigestHistoryResponse
from app.services.digest_orchestrator import DigestOrchestrator
from app.services.wa_service import WhatsAppService
from app.utils.logger import logger

router = APIRouter(prefix="/api/digests", tags=["Digests"])
orchestrator = DigestOrchestrator()
wa_service = WhatsAppService()

@router.get("/history", response_model=List[DigestHistoryResponse])
def get_history(
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db)
):
    """Retrieves list of previously executed/delivered digests."""
    user = repository.get_or_create_user(db, "default@morningmail.ai")
    return repository.get_digest_history(db, user.id, limit=limit)


@router.post("/trigger")
def trigger_digest(db: Session = Depends(get_db)):
    """
    Manually triggers the daily digest generation workflow immediately.
    Fetches new emails, runs AI classifications, and sends a WhatsApp message.
    """
    user = repository.get_or_create_user(db, "default@morningmail.ai")
    try:
        logger.info(f"Manual digest trigger requested for user {user.email}.")
        result = orchestrator.run_digest_flow(db, user.id)
        return result
    except Exception as e:
        logger.error(f"Failed to manually trigger digest flow: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to compile and deliver digest: {str(e)}"
        )


@router.get("/simulator-latest")
def get_simulator_latest():
    """Reads the last simulated WhatsApp digest message from local text logs."""
    latest_msg = wa_service.get_last_simulated_message()
    if not latest_msg:
        return {"content": None, "message": "No simulated messages found in logs."}
    return {"content": latest_msg}
