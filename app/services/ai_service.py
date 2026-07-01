import json
import re
from datetime import datetime, date
from typing import Dict, Any, List, Optional
from app.utils.config import settings
from app.utils.logger import logger
from app.prompts.templates import CLASSIFICATION_SYSTEM_PROMPT, CLASSIFICATION_USER_TEMPLATE

# Optional SDK imports with local imports/try-excepts
try:
    import google.generativeai as genai
except ImportError:
    genai = None

try:
    from openai import OpenAI
except ImportError:
    OpenAI = None


class AIService:
    """Service to handle AI classification of emails."""

    def __init__(self, provider: Optional[str] = None, model: Optional[str] = None):
        self.provider = (provider or settings.DEFAULT_AI_PROVIDER).lower()
        self.model = model or settings.DEFAULT_AI_MODEL
        self.gemini_key = settings.GEMINI_API_KEY
        self.openai_key = settings.OPENAI_API_KEY
        
        # Log config warning if keys are missing
        if self.provider == "gemini" and not self.gemini_key:
            logger.warning("Gemini API key is not configured. Falling back to local heuristic/simulated AI.")
        elif self.provider == "openai" and not self.openai_key:
            logger.warning("OpenAI API key is not configured. Falling back to local heuristic/simulated AI.")

    def classify_email(
        self,
        sender: str,
        subject: str,
        body_snippet: str,
        timestamp: datetime,
        muted_senders: List[str] = None,
        feedback_rules: List[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """Classifies an email as important or unimportant using Gemini, OpenAI, or local simulation."""
        muted_senders = muted_senders or []
        feedback_rules = feedback_rules or []
        
        sender_clean = sender.strip().lower()
        subject_clean = subject.strip().lower()
        body_clean = body_snippet.strip().lower()

        # 1. Hard Check: Muted senders list (Instant Skip)
        for muted in muted_senders:
            if muted in sender_clean:
                logger.info(f"Skipped email from {sender} (Subject: {subject}) because sender is muted.")
                return {
                    "important": False,
                    "category": "Muted",
                    "reason": f"Sender '{muted}' is in your mute list."
                }

        # 2. Hard Check: Rule overrides from feedback (Immediate priority rule check)
        for rule in feedback_rules:
            # Rule format: {"type": "sender"|"subject", "pattern": "string", "action": "important"|"unimportant"}
            rule_type = rule.get("type")
            pattern = rule.get("pattern", "").lower().strip()
            action = rule.get("action")
            
            if not pattern or not rule_type or not action:
                continue

            match = False
            if rule_type == "sender" and pattern in sender_clean:
                match = True
            elif rule_type == "subject" and pattern in subject_clean:
                match = True
            elif rule_type == "body" and pattern in body_clean:
                match = True

            if match:
                logger.info(f"Applying override rule for '{pattern}' -> Action: {action}")
                if action == "unimportant":
                    return {
                        "important": False,
                        "category": "Promotion",
                        "reason": f"User override rule: ignore content matching '{pattern}'"
                    }
                else:
                    return {
                        "important": True,
                        "priority": "High",
                        "category": "Personal",
                        "summary": f"{subject} (User override priority match for '{pattern}')",
                        "action_required": "action" in subject_clean or "submit" in subject_clean or "todo" in subject_clean,
                        "deadline": None
                    }

        # 3. Choose Classification Provider
        if self.provider == "gemini" and self.gemini_key:
            return self._classify_with_gemini(sender, subject, body_snippet, timestamp, muted_senders, feedback_rules)
        elif self.provider == "openai" and self.openai_key:
            return self._classify_with_openai(sender, subject, body_snippet, timestamp, muted_senders, feedback_rules)
        else:
            return self._classify_simulated(sender, subject, body_snippet, timestamp)

    def _classify_with_gemini(
        self,
        sender: str,
        subject: str,
        body_snippet: str,
        timestamp: datetime,
        muted_senders: List[str],
        feedback_rules: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """Calls Gemini API to classify the email."""
        if not genai:
            logger.error("google-generativeai package is not installed. Falling back to simulated mode.")
            return self._classify_simulated(sender, subject, body_snippet, timestamp)

        try:
            genai.configure(api_key=self.gemini_key)
            model_instance = genai.GenerativeModel(
                model_name=self.model,
                system_instruction=CLASSIFICATION_SYSTEM_PROMPT
            )
            
            user_content = CLASSIFICATION_USER_TEMPLATE.format(
                sender=sender,
                subject=subject,
                timestamp=timestamp.strftime("%Y-%m-%d %H:%M:%S"),
                body_snippet=body_snippet,
                muted_senders=json.dumps(muted_senders),
                feedback_rules=json.dumps(feedback_rules),
                current_date=date.today().isoformat()
            )
            
            response = model_instance.generate_content(
                user_content,
                generation_config={"response_mime_type": "application/json"}
            )
            
            return self._parse_json_response(response.text)
        except Exception as e:
            logger.error(f"Gemini classification error: {e}", exc_info=True)
            return self._classify_simulated(sender, subject, body_snippet, timestamp)

    def _classify_with_openai(
        self,
        sender: str,
        subject: str,
        body_snippet: str,
        timestamp: datetime,
        muted_senders: List[str],
        feedback_rules: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """Calls OpenAI API to classify the email."""
        if not OpenAI:
            logger.error("openai package is not installed. Falling back to simulated mode.")
            return self._classify_simulated(sender, subject, body_snippet, timestamp)

        try:
            client = OpenAI(api_key=self.openai_key)
            user_content = CLASSIFICATION_USER_TEMPLATE.format(
                sender=sender,
                subject=subject,
                timestamp=timestamp.strftime("%Y-%m-%d %H:%M:%S"),
                body_snippet=body_snippet,
                muted_senders=json.dumps(muted_senders),
                feedback_rules=json.dumps(feedback_rules),
                current_date=date.today().isoformat()
            )
            
            response = client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": CLASSIFICATION_SYSTEM_PROMPT},
                    {"role": "user", "content": user_content}
                ],
                response_format={"type": "json_object"}
            )
            
            response_text = response.choices[0].message.content
            return self._parse_json_response(response_text)
        except Exception as e:
            logger.error(f"OpenAI classification error: {e}", exc_info=True)
            return self._classify_simulated(sender, subject, body_snippet, timestamp)

    def _parse_json_response(self, text: str) -> Dict[str, Any]:
        """Cleans and parses JSON response from the LLM."""
        try:
            # Clean markdown code blocks if any
            clean_text = text.strip()
            if clean_text.startswith("```"):
                # Match ```json or ``` and strip it
                clean_text = re.sub(r"^```(?:json)?\s*", "", clean_text)
                clean_text = re.sub(r"\s*```$", "", clean_text)
            
            parsed = json.loads(clean_text)
            
            # Basic validation of keys
            if "important" not in parsed:
                parsed["important"] = False
                parsed["category"] = "Other"
                parsed["reason"] = "AI classification skipped important check"
            return parsed
        except Exception as e:
            logger.error(f"Failed to parse JSON response from LLM. Output was: {text}. Error: {e}")
            raise e

    def _classify_simulated(self, sender: str, subject: str, body_snippet: str, timestamp: datetime) -> Dict[str, Any]:
        """Provides high-quality heuristics to simulate classification when no keys are available."""
        s = f"{sender} {subject} {body_snippet}".lower()
        
        # 1. Muted heuristics (for simulating standard filters)
        if any(kw in s for kw in ["newsletter", "digest", "unsubscribe", "opt-out", "promotions", "no-reply"]):
            if any(k in s for k in ["order", "confirmation", "ticket", "flight", "otp", "password", "security", "verification"]):
                pass  # Let transaction/security email pass
            else:
                return {
                    "important": False,
                    "category": "Newsletter",
                    "reason": "Simulated Heuristic: Detected newsletter/unsubscribe link"
                }

        # 2. Promotional Heuristics
        promotional_senders = ["zomato", "swiggy", "amazon", "flipkart", "marketing", "offers", "sale", "discount", "deal"]
        if any(p in sender.lower() for p in promotional_senders) and not any(kw in s for kw in ["order", "receipt", "shipped", "billed"]):
            return {
                "important": False,
                "category": "Promotion",
                "reason": "Simulated Heuristic: Match marketing/promo sender keyword"
            }

        # 3. Career Heuristics
        career_keywords = ["interview", "job", "career", "application", "internship", "hired", "offer", "resume", "hr@"]
        if any(kw in s for kw in career_keywords):
            return {
                "important": True,
                "priority": "High",
                "category": "Career",
                "summary": f"Career update: {subject[:60]}...",
                "action_required": "schedule" in s or "confirm" in s or "reply" in s or "call" in s,
                "deadline": None
            }

        # 4. College Heuristics
        college_keywords = ["assignment", "homework", "submission", "deadline", "professor", "university", "college", "course", "syllabus"]
        if any(kw in s for kw in college_keywords):
            return {
                "important": True,
                "priority": "High",
                "category": "College",
                "summary": f"College notice: {subject[:60]}...",
                "action_required": "submit" in s or "deadline" in s or "due" in s,
                "deadline": date.today().isoformat()  # Mock deadline for demonstration
            }

        # 5. Security & Account
        security_keywords = ["otp", "one-time password", "password reset", "security alert", "unauthorized", "verify your account", "2fa"]
        if any(kw in s for kw in security_keywords):
            return {
                "important": True,
                "priority": "High",
                "category": "Security",
                "summary": f"Security Alert/OTP: {subject[:60]}...",
                "action_required": True,
                "deadline": None
            }

        # 6. Travel & Booking
        travel_keywords = ["flight", "booking", "boarding pass", "ticket", "hotel", "reservation", "uber receipt", "irctc"]
        if any(kw in s for kw in travel_keywords):
            return {
                "important": True,
                "priority": "Medium",
                "category": "Travel",
                "summary": f"Travel itinerary: {subject[:60]}...",
                "action_required": False,
                "deadline": None
            }

        # 7. Orders & Finance
        orders_keywords = ["order confirmed", "package shipped", "delivery", "invoice", "receipt", "payment confirmation", "billed", "bank account"]
        if any(kw in s for kw in orders_keywords):
            return {
                "important": True,
                "priority": "Medium",
                "category": "Orders",
                "summary": f"Transaction/Order: {subject[:60]}...",
                "action_required": False,
                "deadline": None
            }

        # 8. Friends/Personal communication (usually doesn't contain unsubscribe, short subject, normal sender names)
        # In a simulated environment, let's treat anything that looks like direct personal chat as important
        if not ("no-reply" in sender.lower() or "noreply" in sender.lower() or "notification" in sender.lower() or "alerts@" in sender.lower()):
            # Safe default for direct emails
            return {
                "important": True,
                "priority": "Medium",
                "category": "Personal",
                "summary": f"Personal email from {sender.split('<')[0].strip()}: {subject}",
                "action_required": "?" in subject or "?" in body_snippet,
                "deadline": None
            }

        # Default fallback
        return {
            "important": False,
            "category": "Social",
            "reason": "Simulated Heuristic: Lower priority notification or system update"
        }
