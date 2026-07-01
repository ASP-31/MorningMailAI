import json
from datetime import datetime, date
from typing import List, Optional, Dict, Any
from sqlalchemy.orm import Session
from sqlalchemy import desc, and_, or_
from app.models.db_models import User, UserPreference, ProcessedEmail, DigestHistory, AIClassificationCache
from app.utils.logger import logger

# --- User & Preferences ---

def get_or_create_user(db: Session, email: str) -> User:
    """Gets a user by email, or creates one if they don't exist with default preferences."""
    user = db.query(User).filter(User.email == email).first()
    if not user:
        user = User(email=email)
        db.add(user)
        db.commit()
        db.refresh(user)
        
        # Initialize default preferences
        pref = UserPreference(
            user_id=user.id,
            digest_time="07:00",
            timezone="Asia/Kolkata",
            muted_senders="[]",
            feedback_rules="[]",
            ai_provider="gemini",
            ai_model="gemini-1.5-flash",
            include_weather=True,
            weather_location="Mumbai"
        )
        db.add(pref)
        db.commit()
        db.refresh(user)
        logger.info(f"Created new user {email} with default preferences.")
    return user


def get_user_preferences(db: Session, user_id: int) -> Optional[UserPreference]:
    """Retrieves user preferences by user_id."""
    return db.query(UserPreference).filter(UserPreference.user_id == user_id).first()


def update_user_preferences(db: Session, user_id: int, updates: Dict[str, Any]) -> Optional[UserPreference]:
    """Updates user preference columns."""
    pref = get_user_preferences(db, user_id)
    if not pref:
        return None
    
    for key, val in updates.items():
        if hasattr(pref, key):
            # If the field should be a JSON string, encode it
            if key in ["muted_senders", "feedback_rules"] and not isinstance(val, str):
                setattr(pref, key, json.dumps(val))
            else:
                setattr(pref, key, val)
                
    db.commit()
    db.refresh(pref)
    return pref

# --- Muted Senders & Rules ---

def get_muted_senders(db: Session, user_id: int) -> List[str]:
    """Gets the list of muted senders for a user."""
    pref = get_user_preferences(db, user_id)
    if not pref or not pref.muted_senders:
        return []
    try:
        return json.loads(pref.muted_senders)
    except Exception:
        return []


def add_muted_sender(db: Session, user_id: int, sender: str) -> List[str]:
    """Adds a sender (email or domain) to the user's mute list."""
    senders = get_muted_senders(db, user_id)
    sender_clean = sender.strip().lower()
    if sender_clean not in senders:
        senders.append(sender_clean)
        update_user_preferences(db, user_id, {"muted_senders": senders})
    return senders


def remove_muted_sender(db: Session, user_id: int, sender: str) -> List[str]:
    """Removes a sender from the user's mute list."""
    senders = get_muted_senders(db, user_id)
    sender_clean = sender.strip().lower()
    if sender_clean in senders:
        senders.remove(sender_clean)
        update_user_preferences(db, user_id, {"muted_senders": senders})
    return senders

# --- Processed Emails ---

def is_email_processed(db: Session, user_id: int, gmail_message_id: str) -> bool:
    """Checks if a Gmail message has already been processed."""
    return db.query(ProcessedEmail).filter(
        ProcessedEmail.user_id == user_id,
        ProcessedEmail.gmail_message_id == gmail_message_id
    ).first() is not None


def save_processed_email(db: Session, user_id: int, email_data: Dict[str, Any]) -> ProcessedEmail:
    """Saves a processed email and its AI classification metadata."""
    # Ensure deadline is a date object if it's a string
    deadline_val = email_data.get("deadline")
    if isinstance(deadline_val, str) and deadline_val:
        try:
            deadline_val = datetime.strptime(deadline_val, "%Y-%m-%d").date()
        except ValueError:
            deadline_val = None
    elif not isinstance(deadline_val, (date, datetime)) and deadline_val:
        deadline_val = None

    processed_email = ProcessedEmail(
        user_id=user_id,
        gmail_message_id=email_data["gmail_message_id"],
        sender=email_data["sender"],
        subject=email_data["subject"],
        timestamp=email_data["timestamp"],
        body_snippet=email_data["body_snippet"],
        important=email_data.get("important", False),
        priority=email_data.get("priority", "Low"),
        category=email_data.get("category", "Uncategorized"),
        summary=email_data.get("summary", ""),
        action_required=email_data.get("action_required", False),
        deadline=deadline_val,
        reason=email_data.get("reason"),
        user_feedback=email_data.get("user_feedback")
    )
    db.add(processed_email)
    db.commit()
    db.refresh(processed_email)
    return processed_email


def get_processed_emails(
    db: Session,
    user_id: int,
    limit: int = 50,
    offset: int = 0,
    important_only: Optional[bool] = None,
    category: Optional[str] = None,
    search_query: Optional[str] = None
) -> List[ProcessedEmail]:
    """Queries processed emails with filtering, search, and pagination."""
    query = db.query(ProcessedEmail).filter(ProcessedEmail.user_id == user_id)
    
    if important_only is not None:
        query = query.filter(ProcessedEmail.important == important_only)
    
    if category and category != "All":
        query = query.filter(ProcessedEmail.category == category)
        
    if search_query:
        search_filter = or_(
            ProcessedEmail.sender.ilike(f"%{search_query}%"),
            ProcessedEmail.subject.ilike(f"%{search_query}%"),
            ProcessedEmail.body_snippet.ilike(f"%{search_query}%"),
            ProcessedEmail.summary.ilike(f"%{search_query}%")
        )
        query = query.filter(search_filter)
        
    return query.order_by(desc(ProcessedEmail.timestamp)).offset(offset).limit(limit).all()


def update_email_feedback(db: Session, email_id: int, feedback: str) -> Optional[ProcessedEmail]:
    """Updates the user feedback status ('thumbs_up', 'thumbs_down', 'muted') for an email."""
    email = db.query(ProcessedEmail).filter(ProcessedEmail.id == email_id).first()
    if email:
        email.user_feedback = feedback
        db.commit()
        db.refresh(email)
    return email

# --- Digest History ---

def save_digest_history(
    db: Session,
    user_id: int,
    total_emails_processed: int,
    important_count: int,
    unimportant_count: int,
    digest_content: str,
    status: str = "success",
    error_message: Optional[str] = None
) -> DigestHistory:
    """Saves an execution log entry for a daily digest."""
    history = DigestHistory(
        user_id=user_id,
        sent_at=datetime.utcnow(),
        status=status,
        total_emails_processed=total_emails_processed,
        important_count=important_count,
        unimportant_count=unimportant_count,
        digest_content=digest_content,
        error_message=error_message
    )
    db.add(history)
    db.commit()
    db.refresh(history)
    return history


def get_digest_history(db: Session, user_id: int, limit: int = 20) -> List[DigestHistory]:
    """Retrieves previous daily digest logs."""
    return db.query(DigestHistory).filter(DigestHistory.user_id == user_id).order_by(
        desc(DigestHistory.sent_at)
    ).limit(limit).all()

# --- AI Classification Cache ---

def get_cached_classification(db: Session, email_hash: str) -> Optional[Dict[str, Any]]:
    """Gets cached AI classification by hash of sender + subject + body_snippet."""
    cache_item = db.query(AIClassificationCache).filter(
        AIClassificationCache.email_hash == email_hash
    ).first()
    if cache_item:
        try:
            return json.loads(cache_item.classification_json)
        except Exception:
            return None
    return None


def cache_classification(db: Session, email_hash: str, classification_data: Dict[str, Any]) -> AIClassificationCache:
    """Caches AI classification data."""
    # Delete any existing entry with the same hash
    db.query(AIClassificationCache).filter(AIClassificationCache.email_hash == email_hash).delete()
    
    cache_item = AIClassificationCache(
        email_hash=email_hash,
        classification_json=json.dumps(classification_data)
    )
    db.add(cache_item)
    db.commit()
    db.refresh(cache_item)
    return cache_item
