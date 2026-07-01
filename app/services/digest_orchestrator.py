import hashlib
import json
from datetime import datetime, timedelta, date
from typing import Dict, Any, List
from sqlalchemy.orm import Session

from app.utils.logger import logger
from app.database import repository
from app.services.gmail_service import GmailService
from app.services.ai_service import AIService
from app.services.wa_service import WhatsAppService
from app.services.weather_service import WeatherService


class DigestOrchestrator:
    """Orchestrates the entire flow from Gmail fetch to AI processing to WhatsApp delivery."""

    def __init__(self):
        self.gmail_service = GmailService()
        self.wa_service = WhatsAppService()
        self.weather_service = WeatherService()

    def run_digest_flow(self, db: Session, user_id: int) -> Dict[str, Any]:
        """Runs the complete daily digest generation flow for a user."""
        logger.info(f"Starting digest workflow execution for user_id={user_id}...")
        
        # 1. Retrieve user preferences
        pref = repository.get_user_preferences(db, user_id)
        if not pref:
            raise ValueError(f"Preferences not found for user_id {user_id}")
            
        # Parse list fields
        try:
            muted_senders = json.loads(pref.muted_senders)
        except Exception:
            muted_senders = []
            
        try:
            feedback_rules = json.loads(pref.feedback_rules)
        except Exception:
            feedback_rules = []

        # 2. Determine timeframe 'since'
        # Retrieve the last successful digest
        history = repository.get_digest_history(db, user_id, limit=5)
        last_success = None
        for h in history:
            if h.status == "success":
                last_success = h
                break
                
        if last_success:
            # Fetch emails since the last successful digest
            since_datetime = last_success.sent_at
            logger.info(f"Last successful digest was sent at {since_datetime}. Fetching emails since then.")
        else:
            # Default to last 24 hours
            since_datetime = datetime.utcnow() - timedelta(hours=24)
            logger.info(f"No previous successful digest found. Fetching emails from last 24 hours: {since_datetime}")

        # Guard against excessively large queries (e.g. if the system was down for weeks)
        max_lookback = datetime.utcnow() - timedelta(days=7)
        if since_datetime < max_lookback:
            since_datetime = max_lookback
            logger.info(f"Cap lookback timeframe to 7 days: {since_datetime}")

        # Initialize AI Service with user's settings
        ai_service = AIService(provider=pref.ai_provider, model=pref.ai_model)

        emails_processed = 0
        important_emails = []
        ignored_emails = []
        ignored_categories = {}  # E.g. {"Newsletter": 5, "Promotion": 10}

        try:
            # 3. Fetch emails from Gmail
            emails, updated_creds = self.gmail_service.fetch_emails(pref.gmail_credentials, since_datetime)
            
            # If OAuth credentials refreshed, persist them
            if updated_creds:
                repository.update_user_preferences(db, user_id, {"gmail_credentials": updated_creds})
                
            logger.info(f"Fetched {len(emails)} new emails to process.")

            # 4. Classify and process each email
            for email in emails:
                msg_id = email["gmail_message_id"]
                
                # Check for duplicates
                if repository.is_email_processed(db, user_id, msg_id):
                    logger.info(f"Email ID {msg_id} already processed. Skipping.")
                    continue
                
                # Check cache using SHA-256 of sender + subject + snippet
                email_hash_str = f"{email['sender']}|{email['subject']}|{email['body_snippet']}"
                email_hash = hashlib.sha256(email_hash_str.encode("utf-8")).hexdigest()
                
                classification = repository.get_cached_classification(db, email_hash)
                
                if classification:
                    logger.info(f"Found cached classification for email ID {msg_id}.")
                else:
                    logger.info(f"Classifying email ID {msg_id} (Sender: {email['sender']}, Subject: {email['subject']})...")
                    classification = ai_service.classify_email(
                        sender=email["sender"],
                        subject=email["subject"],
                        body_snippet=email["body_snippet"],
                        timestamp=email["timestamp"],
                        muted_senders=muted_senders,
                        feedback_rules=feedback_rules
                    )
                    # Save to cache
                    repository.cache_classification(db, email_hash, classification)

                # Combine fetched email data with AI classification results
                email_record_data = {
                    "gmail_message_id": msg_id,
                    "sender": email["sender"],
                    "subject": email["subject"],
                    "timestamp": email["timestamp"],
                    "body_snippet": email["body_snippet"],
                    "important": classification.get("important", False),
                    "priority": classification.get("priority", "Low"),
                    "category": classification.get("category", "Uncategorized"),
                    "summary": classification.get("summary", ""),
                    "action_required": classification.get("action_required", False),
                    "deadline": classification.get("deadline"),
                    "reason": classification.get("reason"),
                    "user_feedback": None
                }

                # Save email classification details to DB
                repository.save_processed_email(db, user_id, email_record_data)
                emails_processed += 1

                if email_record_data["important"]:
                    important_emails.append(email_record_data)
                else:
                    ignored_emails.append(email_record_data)
                    cat = email_record_data["category"]
                    ignored_categories[cat] = ignored_categories.get(cat, 0) + 1

            # 5. Compile Digest Text
            digest_content = self.compile_digest_text(
                important_emails=important_emails,
                ignored_categories=ignored_categories,
                include_weather=pref.include_weather,
                weather_location=pref.weather_location
            )

            # 6. Deliver digest via WhatsApp
            logger.info("Transmitting compiled digest via WhatsApp...")
            wa_success = self.wa_service.send_digest(digest_content)
            
            # 7. Record to History DB
            status_str = "success" if wa_success else "failed"
            err_msg = None if wa_success else "WhatsApp delivery API failed."
            
            repository.save_digest_history(
                db=db,
                user_id=user_id,
                total_emails_processed=emails_processed,
                important_count=len(important_emails),
                unimportant_count=len(ignored_emails),
                digest_content=digest_content,
                status=status_str,
                error_message=err_msg
            )
            
            logger.info(f"Digest workflow execution finished with status: {status_str}")
            return {
                "status": status_str,
                "emails_checked": len(emails),
                "emails_processed": emails_processed,
                "important_count": len(important_emails),
                "unimportant_count": len(ignored_emails),
                "digest": digest_content,
                "error": err_msg
            }
            
        except Exception as e:
            logger.error(f"Digest workflow run failed: {e}", exc_info=True)
            # Record failed history log
            repository.save_digest_history(
                db=db,
                user_id=user_id,
                total_emails_processed=emails_processed,
                important_count=len(important_emails),
                unimportant_count=len(ignored_emails),
                digest_content="Execution Failed.",
                status="failed",
                error_message=str(e)
            )
            raise e

    def compile_digest_text(
        self,
        important_emails: List[Dict[str, Any]],
        ignored_categories: Dict[str, int],
        include_weather: bool,
        weather_location: str
    ) -> str:
        """Assembles and formats the morning digest text message."""
        lines = []
        lines.append("🌅 *MorningMail AI Digest*")
        lines.append("")
        
        # Append Weather if enabled
        if include_weather and weather_location:
            weather_text = self.weather_service.get_weather_summary(weather_location)
            if weather_text:
                lines.append(weather_text)
                lines.append("")

        lines.append(f"You received *{len(important_emails)} important* email(s).")
        lines.append("")

        if len(important_emails) > 0:
            # Group important emails by category
            category_groups = {}
            for email in important_emails:
                cat = email["category"]
                category_groups.setdefault(cat, []).append(email)
                
            # Emojis for categories
            category_emojis = {
                "College": "📚",
                "Career": "💼",
                "Orders": "📦",
                "Banking": "💳",
                "Personal": "👤",
                "Security": "⚠️",
                "Travel": "✈️",
                "Updates": "🔔",
                "Other": "✉️"
            }

            for category, emails in category_groups.items():
                emoji = category_emojis.get(category, "✉️")
                lines.append(f"{emoji} *{category}*")
                for email in emails:
                    lines.append(f"• {email['summary']}")
                lines.append("")

            # Action Required Section
            action_items = [e for e in important_emails if e["action_required"]]
            if action_items:
                lines.append("🚨 *Action Required*")
                for item in action_items:
                    deadline_str = f" (Deadline: {item['deadline']})" if item.get("deadline") else ""
                    lines.append(f"• {item['summary']}{deadline_str}")
                lines.append("")

        # Ignored count metrics section
        if ignored_categories:
            lines.append("⚡ _Ignored:_")
            for cat, count in ignored_categories.items():
                lines.append(f"• {count} {cat.lower()}(s)")
        else:
            lines.append("⚡ _Ignored: None_")
            
        return "\n".join(lines)
