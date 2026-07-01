import json
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List, Dict, Any

from app.database.connection import get_db
from app.database import repository
from app.schemas.api_schemas import PreferenceUpdate, MuteRequest, RuleOverride
from app.scheduler.scheduler import reschedule_digest_job
from app.utils.logger import logger

router = APIRouter(prefix="/api/preferences", tags=["Preferences"])

@router.get("")
def get_preferences(db: Session = Depends(get_db)):
    """Retrieves current user preferences."""
    user = repository.get_or_create_user(db, "default@morningmail.ai")
    pref = repository.get_user_preferences(db, user.id)
    if not pref:
        raise HTTPException(status_code=404, detail="Preferences not found.")
        
    try:
        muted_senders = json.loads(pref.muted_senders)
    except Exception:
        muted_senders = []
        
    try:
        feedback_rules = json.loads(pref.feedback_rules)
    except Exception:
        feedback_rules = []

    return {
        "digest_time": pref.digest_time,
        "timezone": pref.timezone,
        "whatsapp_number": pref.whatsapp_number,
        "muted_senders": muted_senders,
        "feedback_rules": feedback_rules,
        "ai_provider": pref.ai_provider,
        "ai_model": pref.ai_model,
        "include_weather": pref.include_weather,
        "weather_location": pref.weather_location
    }


@router.put("")
def update_preferences(payload: PreferenceUpdate, db: Session = Depends(get_db)):
    """Updates user configuration settings and reschedules background digest tasks."""
    user = repository.get_or_create_user(db, "default@morningmail.ai")
    
    # Filter out None values to avoid overwriting unsubmitted parameters
    update_dict = {k: v for k, v in payload.dict().items() if v is not None}
    
    updated_pref = repository.update_user_preferences(db, user.id, update_dict)
    if not updated_pref:
        raise HTTPException(status_code=404, detail="Failed to update preferences.")
        
    # Trigger dynamic scheduler update if schedule time or timezone changes
    if "digest_time" in update_dict or "timezone" in update_dict:
        reschedule_digest_job(db, user.id)
        
    logger.info(f"Preferences updated successfully for user {user.email}.")
    return {"status": "success", "message": "Preferences updated successfully."}


@router.get("/mutes", response_model=List[str])
def get_mutes(db: Session = Depends(get_db)):
    """Retrieves list of muted senders."""
    user = repository.get_or_create_user(db, "default@morningmail.ai")
    return repository.get_muted_senders(db, user.id)


@router.post("/mutes")
def add_mute(payload: MuteRequest, db: Session = Depends(get_db)):
    """Adds an email or domain to the mute list."""
    user = repository.get_or_create_user(db, "default@morningmail.ai")
    mutes = repository.add_muted_sender(db, user.id, payload.sender)
    logger.info(f"Muted sender '{payload.sender}' added for user {user.email}.")
    return {"status": "success", "muted_senders": mutes}


@router.delete("/mutes")
def delete_mute(payload: MuteRequest, db: Session = Depends(get_db)):
    """Removes an email or domain from the mute list."""
    user = repository.get_or_create_user(db, "default@morningmail.ai")
    mutes = repository.remove_muted_sender(db, user.id, payload.sender)
    logger.info(f"Muted sender '{payload.sender}' removed for user {user.email}.")
    return {"status": "success", "muted_senders": mutes}


@router.get("/rules", response_model=List[Dict[str, Any]])
def get_rules(db: Session = Depends(get_db)):
    """Retrieves custom email classification overriding rules."""
    user = repository.get_or_create_user(db, "default@morningmail.ai")
    pref = repository.get_user_preferences(db, user.id)
    if not pref or not pref.feedback_rules:
        return []
    try:
        return json.loads(pref.feedback_rules)
    except Exception:
        return []


@router.post("/rules")
def add_rule(rule: RuleOverride, db: Session = Depends(get_db)):
    """Appends a new classification rule override."""
    user = repository.get_or_create_user(db, "default@morningmail.ai")
    pref = repository.get_user_preferences(db, user.id)
    if not pref:
        raise HTTPException(status_code=404, detail="Preferences not found.")
        
    try:
        rules = json.loads(pref.feedback_rules)
    except Exception:
        rules = []

    # Clean and validate pattern
    rule_dict = {
        "type": rule.type,
        "pattern": rule.pattern.strip(),
        "action": rule.action
    }
    
    # Avoid duplicate rules
    if rule_dict not in rules:
        rules.append(rule_dict)
        repository.update_user_preferences(db, user.id, {"feedback_rules": rules})
        
    logger.info(f"Added custom override rule: {rule_dict}")
    return {"status": "success", "feedback_rules": rules}


@router.delete("/rules/{index}")
def delete_rule(index: int, db: Session = Depends(get_db)):
    """Deletes a custom classification rule override by its index."""
    user = repository.get_or_create_user(db, "default@morningmail.ai")
    pref = repository.get_user_preferences(db, user.id)
    if not pref:
        raise HTTPException(status_code=404, detail="Preferences not found.")
        
    try:
        rules = json.loads(pref.feedback_rules)
    except Exception:
        rules = []

    if index < 0 or index >= len(rules):
        raise HTTPException(status_code=400, detail="Invalid rule index.")
        
    removed = rules.pop(index)
    repository.update_user_preferences(db, user.id, {"feedback_rules": rules})
    logger.info(f"Removed custom override rule: {removed}")
    return {"status": "success", "feedback_rules": rules}
