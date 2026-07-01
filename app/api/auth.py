import uuid
import json
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.database import repository
from app.services.gmail_service import GmailService
from app.utils.logger import logger

router = APIRouter(prefix="/api/auth", tags=["Authentication"])
gmail_service = GmailService()

# In-memory store for anti-CSRF OAuth state verification
oauth_states = set()

@router.get("/gmail/login")
def gmail_login():
    """Generates and redirects the user to Google OAuth consent screen."""
    state = str(uuid.uuid4())
    oauth_states.add(state)
    
    try:
        auth_url = gmail_service.get_authorization_url(state)
        return RedirectResponse(auth_url)
    except Exception as e:
        logger.error(f"Failed to generate OAuth URL: {e}")
        raise HTTPException(
            status_code=400,
            detail=f"Gmail OAuth is not configured properly in .env: {str(e)}"
        )


@router.get("/gmail/callback")
def gmail_callback(
    code: str = Query(None),
    state: str = Query(None),
    error: str = Query(None),
    db: Session = Depends(get_db)
):
    """
    OAuth 2.0 Redirect Callback Endpoint.
    Receives auth code, exchanges it for credentials, and saves them.
    """
    if error:
        logger.error(f"Gmail OAuth callback error: {error}")
        return RedirectResponse(url="/?oauth=failed&error=" + error)
        
    if not code or not state:
        raise HTTPException(status_code=400, detail="Missing code or state parameters.")

    # CSRF Check
    if state not in oauth_states:
        logger.error(f"OAuth state mismatch. Received state {state} was not recognized.")
        raise HTTPException(status_code=400, detail="OAuth state verification failed. Potential CSRF.")
    
    oauth_states.remove(state)

    try:
        # Save credentials for default user 1
        user = repository.get_or_create_user(db, "default@morningmail.ai")
        
        credentials_json = gmail_service.exchange_code_for_credentials(code)
        repository.update_user_preferences(db, user.id, {"gmail_credentials": credentials_json})
        
        logger.info(f"Gmail OAuth account linked successfully for user {user.email}.")
        
        # Redirect back to the frontend homepage
        return RedirectResponse(url="/?oauth=success")
    except Exception as e:
        logger.error(f"Failed to complete OAuth callback exchange: {e}", exc_info=True)
        return RedirectResponse(url=f"/?oauth=failed&error={str(e)}")


@router.get("/gmail/status")
def gmail_status(db: Session = Depends(get_db)):
    """Checks if the user has authenticated and connected their Gmail account."""
    user = repository.get_or_create_user(db, "default@morningmail.ai")
    pref = repository.get_user_preferences(db, user.id)
    
    is_connected = False
    if pref and pref.gmail_credentials:
        try:
            # Simple check to see if credentials exist and are structural
            creds_data = json.loads(pref.gmail_credentials)
            is_connected = bool(creds_data.get("refresh_token") or creds_data.get("token"))
        except Exception:
            is_connected = False
            
    # Include whether client credentials exist in env
    client_configured = gmail_service.is_oauth_configured
            
    return {
        "connected": is_connected,
        "oauth_configured_in_env": client_configured,
        "email": user.email if is_connected else None
    }


@router.post("/gmail/disconnect")
def gmail_disconnect(db: Session = Depends(get_db)):
    """Removes stored Gmail credentials from user preferences."""
    user = repository.get_or_create_user(db, "default@morningmail.ai")
    repository.update_user_preferences(db, user.id, {"gmail_credentials": None})
    logger.info(f"Gmail credentials disconnected for user {user.email}.")
    return {"status": "success", "message": "Gmail account disconnected successfully."}
