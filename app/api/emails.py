import json
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from typing import List, Optional

from app.database.connection import get_db
from app.database import repository
from app.schemas.api_schemas import EmailResponse, FeedbackRequest
from app.utils.logger import logger

router = APIRouter(prefix="/api/emails", tags=["Emails"])

@router.get("", response_model=List[EmailResponse])
def get_emails(
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    important_only: Optional[bool] = Query(None),
    category: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    db: Session = Depends(get_db)
):
    """Retrieves list of processed emails with filtering and pagination."""
    user = repository.get_or_create_user(db, "default@morningmail.ai")
    emails = repository.get_processed_emails(
        db=db,
        user_id=user.id,
        limit=limit,
        offset=offset,
        important_only=important_only,
        category=category,
        search_query=search
    )
    return emails


@router.post("/{email_id}/feedback")
def submit_email_feedback(
    email_id: int,
    payload: FeedbackRequest,
    db: Session = Depends(get_db)
):
    """
    Submits user feedback ('thumbs_up', 'thumbs_down', 'muted') for an email.
    Learns from feedback by automatically creating mute lists or priority overrides.
    """
    user = repository.get_or_create_user(db, "default@morningmail.ai")
    
    # 1. Fetch the target email
    email = db.query(repository.ProcessedEmail).filter(
        repository.ProcessedEmail.id == email_id,
        repository.ProcessedEmail.user_id == user.id
    ).first()
    
    if not email:
        raise HTTPException(status_code=404, detail="Email not found.")

    feedback_type = payload.feedback.lower().strip()
    if feedback_type not in ["thumbs_up", "thumbs_down", "muted"]:
        raise HTTPException(status_code=400, detail="Invalid feedback type. Must be thumbs_up, thumbs_down, or muted.")

    # 2. Update feedback in the email record
    repository.update_email_feedback(db, email_id, feedback_type)

    # 3. Learning loop: create custom rules automatically based on user choices
    pref = repository.get_user_preferences(db, user.id)
    if not pref:
        raise HTTPException(status_code=404, detail="User preferences not found.")
        
    try:
        rules = json.loads(pref.feedback_rules)
    except Exception:
        rules = []

    sender_clean = email.sender.lower().strip()
    
    # Extract email domain/address cleanly for routing
    email_address = sender_clean
    if "<" in sender_clean and ">" in sender_clean:
        email_address = sender_clean.split("<")[1].split(">")[0].strip()

    if feedback_type == "muted":
        # Add sender to mute list
        repository.add_muted_sender(db, user.id, email_address)
        logger.info(f"Feedback Learning: Automatically muted sender {email_address} for user {user.email}.")
        
    elif feedback_type == "thumbs_down":
        # AI classified as important, but user rejected it
        # Create a rule to force sender unimportant in the future
        new_rule = {"type": "sender", "pattern": email_address, "action": "unimportant"}
        if new_rule not in rules:
            rules.append(new_rule)
            repository.update_user_preferences(db, user.id, {"feedback_rules": rules})
            logger.info(f"Feedback Learning: Added rule override to ignore sender {email_address}.")
            
    elif feedback_type == "thumbs_up":
        # AI classified as unimportant, but user says it was important
        # Create a rule to force sender important in the future
        new_rule = {"type": "sender", "pattern": email_address, "action": "important"}
        if new_rule not in rules:
            rules.append(new_rule)
            repository.update_user_preferences(db, user.id, {"feedback_rules": rules})
            logger.info(f"Feedback Learning: Added rule override to prioritize sender {email_address}.")

    return {
        "status": "success",
        "message": f"Feedback '{feedback_type}' saved successfully. Classification preferences updated.",
        "email_id": email_id,
        "feedback": feedback_type
    }
