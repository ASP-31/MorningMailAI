import os
import json
import base64
import datetime
from typing import List, Dict, Any, Optional, Tuple
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build
from google.auth.transport.requests import Request
from app.utils.config import settings
from app.utils.logger import logger

# OAuth Scopes required for reading Gmail messages
SCOPES = ['https://www.googleapis.com/auth/gmail.readonly']

class GmailService:
    """Service to handle Gmail integration, OAuth flow, and email retrieval."""

    def __init__(self):
        self.client_id = settings.GMAIL_CLIENT_ID
        self.client_secret = settings.GMAIL_CLIENT_SECRET
        self.redirect_uri = settings.GMAIL_REDIRECT_URI
        self.is_oauth_configured = bool(self.client_id and self.client_secret)

        if not self.is_oauth_configured:
            logger.warning("Gmail OAuth Client ID/Secret not configured. Gmail Service will run in SIMULATOR mode.")

    def get_authorization_url(self, state: str) -> str:
        """Generates the Google OAuth authorization URL for the user."""
        if not self.is_oauth_configured:
            raise ValueError("Gmail OAuth Client ID and Secret are not configured.")
        
        client_config = {
            "web": {
                "client_id": self.client_id,
                "client_secret": self.client_secret,
                "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                "token_uri": "https://oauth2.googleapis.com/token",
                "redirect_uris": [self.redirect_uri]
            }
        }
        
        flow = Flow.from_client_config(client_config, scopes=SCOPES, state=state)
        flow.redirect_uri = self.redirect_uri
        
        # prompt='consent' forces getting a refresh token
        authorization_url, _ = flow.authorization_url(
            access_type='offline',
            prompt='consent',
            include_granted_scopes='true'
        )
        return authorization_url

    def exchange_code_for_credentials(self, code: str) -> str:
        """Exchanges authorization code for credentials and returns token string."""
        if not self.is_oauth_configured:
            raise ValueError("Gmail OAuth Client ID and Secret are not configured.")
            
        client_config = {
            "web": {
                "client_id": self.client_id,
                "client_secret": self.client_secret,
                "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                "token_uri": "https://oauth2.googleapis.com/token",
                "redirect_uris": [self.redirect_uri]
            }
        }
        
        flow = Flow.from_client_config(client_config, scopes=SCOPES)
        flow.redirect_uri = self.redirect_uri
        flow.fetch_token(code=code)
        
        creds = flow.credentials
        creds_dict = {
            'token': creds.token,
            'refresh_token': creds.refresh_token,
            'token_uri': creds.token_uri,
            'client_id': creds.client_id,
            'client_secret': creds.client_secret,
            'scopes': creds.scopes
        }
        return json.dumps(creds_dict)

    def _get_gmail_client(self, creds_json: str) -> Tuple[Any, Optional[str]]:
        """Returns the Gmail API client. Refreshes credentials if expired."""
        try:
            creds_data = json.loads(creds_json)
            creds = Credentials.from_authorized_user_info(creds_data, scopes=SCOPES)
            
            updated_creds_json = None
            if creds.expired and creds.refresh_token:
                logger.info("Gmail OAuth access token expired. Refreshing token...")
                creds.refresh(Request())
                
                updated_dict = {
                    'token': creds.token,
                    'refresh_token': creds.refresh_token,
                    'token_uri': creds.token_uri,
                    'client_id': creds.client_id,
                    'client_secret': creds.client_secret,
                    'scopes': creds.scopes
                }
                updated_creds_json = json.dumps(updated_dict)
                logger.info("Gmail OAuth access token refreshed successfully.")
                
            service = build('gmail', 'v1', credentials=creds)
            return service, updated_creds_json
        except Exception as e:
            logger.error(f"Error building Gmail client: {e}", exc_info=True)
            raise e

    def fetch_emails(
        self,
        creds_json: Optional[str],
        since_datetime: datetime.datetime
    ) -> Tuple[List[Dict[str, Any]], Optional[str]]:
        """
        Fetches emails received since since_datetime.
        Returns a list of parsed emails and updated credentials (if they were refreshed).
        """
        if not self.is_oauth_configured or not creds_json:
            logger.info("No Gmail authorization or keys. Fetching mock simulated emails.")
            return self._fetch_mock_emails(since_datetime), None

        service, updated_creds = self._get_gmail_client(creds_json)
        
        # Convert since_datetime to Unix epoch timestamp for Gmail query (after:<timestamp_seconds>)
        epoch_seconds = int(since_datetime.timestamp())
        query = f"after:{epoch_seconds}"
        logger.info(f"Querying Gmail messages with: {query}")
        
        try:
            results = service.users().messages().list(userId='me', q=query).execute()
            messages = results.get('messages', [])
            
            parsed_emails = []
            for msg_summary in messages:
                msg_id = msg_summary['id']
                try:
                    msg = service.users().messages().get(userId='me', id=msg_id, format='full').execute()
                    parsed = self._parse_gmail_message(msg)
                    if parsed:
                        parsed_emails.append(parsed)
                except Exception as ex:
                    logger.error(f"Failed to fetch individual Gmail message {msg_id}: {ex}")
                    
            # Sort chronologically
            parsed_emails.sort(key=lambda x: x["timestamp"])
            return parsed_emails, updated_creds
        except Exception as e:
            logger.error(f"Failed to list Gmail messages: {e}", exc_info=True)
            raise e

    def _parse_gmail_message(self, message: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Parses raw Gmail API message resource into clean fields."""
        try:
            headers = message['payload']['headers']
            msg_id = message['id']
            snippet = message.get('snippet', '')
            
            subject = "No Subject"
            sender = "Unknown Sender"
            date_str = ""
            
            for header in headers:
                name = header['name'].lower()
                if name == 'subject':
                    subject = header['value']
                elif name == 'from':
                    sender = header['value']
                elif name == 'date':
                    date_str = header['value']
            
            # Parse Date Header
            timestamp = datetime.datetime.utcnow()
            if date_str:
                # Basic parsing attempts for standard RFC 2822 date formats
                # Example: Wed, 1 Jul 2026 14:19:16 +0530
                try:
                    # Strip off timezone offset text if any (e.g. (UTC))
                    date_clean = re.sub(r'\s*\([^)]*\)$', '', date_str.strip())
                    # Convert to datetime
                    # Clean day of week prefix if present
                    if ',' in date_clean:
                        date_clean = date_clean.split(',', 1)[1].strip()
                    # Parse standard formats
                    formats = [
                        "%d %b %Y %H:%M:%S %z",
                        "%d %b %Y %H:%M:%S %Z",
                        "%d %b %Y %H:%M:%S",
                        "%Y-%m-%d %H:%M:%S"
                    ]
                    for fmt in formats:
                        try:
                            # Parse
                            dt = datetime.datetime.strptime(date_clean, fmt)
                            if dt.tzinfo:
                                # Convert to naive UTC
                                timestamp = dt.astimezone(datetime.timezone.utc).replace(tzinfo=None)
                            else:
                                timestamp = dt
                            break
                        except ValueError:
                            continue
                except Exception as parse_err:
                    logger.warning(f"Could not parse Gmail date string '{date_str}': {parse_err}. Using current time.")
            
            # Retrieve body content
            body = self._extract_body(message['payload'])
            if not body:
                body = snippet or "No body content available."
                
            return {
                "gmail_message_id": msg_id,
                "sender": sender,
                "subject": subject,
                "timestamp": timestamp,
                "body_snippet": body[:2000]  # Limit body content size for AI analysis
            }
        except Exception as e:
            logger.error(f"Error parsing message payload: {e}", exc_info=True)
            return None

    def _extract_body(self, payload: Dict[str, Any]) -> str:
        """Recursively extracts plain text body from the Gmail message payload."""
        mime_type = payload.get('mimeType', '')
        body_data = payload.get('body', {}).get('data', '')
        
        if mime_type == 'text/plain' and body_data:
            try:
                return base64.urlsafe_b64decode(body_data).decode('utf-8')
            except Exception:
                return ""
                
        if 'parts' in payload:
            # Recursively check parts
            for part in payload['parts']:
                part_body = self._extract_body(part)
                if part_body:
                    return part_body
                    
        # If no plain text found, check HTML body and strip simple HTML tags
        if mime_type == 'text/html' and body_data:
            try:
                html = base64.urlsafe_b64decode(body_data).decode('utf-8')
                # Strip simple tags
                text = re.sub(r'<[^>]+>', ' ', html)
                # Normalize spaces
                return re.sub(r'\s+', ' ', text).strip()
            except Exception:
                return ""
                
        return ""

    def _fetch_mock_emails(self, since_datetime: datetime.datetime) -> List[Dict[str, Any]]:
        """Generates dynamic mock emails representing a typical inbox for simulation and demo runs."""
        logger.info("Generating mock emails since: " + since_datetime.isoformat())
        
        # We generate a list of mock emails.
        # Include a mix of important and unimportant categories
        mock_data = [
            {
                "gmail_message_id": "mock_msg_001",
                "sender": "Professor Sharma <s.sharma@university.edu>",
                "subject": "Database Systems - Assignment 3 Deadline Extension",
                "timestamp": since_datetime + datetime.timedelta(minutes=10),
                "body_snippet": "Dear Students,\n\nDue to server downtime on the college submission portal, the deadline for Database Systems Assignment 3 has been extended to Friday, July 3rd, at 11:59 PM. Please submit your SQL files via the portal before the new time limit.\n\nRegards,\nProf. Sharma"
            },
            {
                "gmail_message_id": "mock_msg_002",
                "sender": "Zomato Tasty Bites <noreply@zomato.com>",
                "subject": "Hungry? Grab 50% OFF on your favorite Biryani today!",
                "timestamp": since_datetime + datetime.timedelta(minutes=30),
                "body_snippet": "Craving delicious food? Zomato has you covered. Get up to 50% off (max Rs. 100) using code CRAVE50. Order now and enjoy hot delivery at your doorstep! Offer valid for select restaurants only. Terms and conditions apply."
            },
            {
                "gmail_message_id": "mock_msg_003",
                "sender": "HR Team - ABC Technologies <hr@abctech.com>",
                "subject": "Invitation for Interview: Software Engineering Intern Role",
                "timestamp": since_datetime + datetime.timedelta(hours=1),
                "body_snippet": "Hi Candidate,\n\nWe were impressed by your resume for the Software Engineering Intern position. We would like to invite you for a 45-minute technical interview on Microsoft Teams this Friday, July 3rd, at 10:00 AM. Please reply to this email to confirm your availability.\n\nBest,\nHR Operations ABC Tech"
            },
            {
                "gmail_message_id": "mock_msg_004",
                "sender": "LinkedIn Notifications <updates@linkedin.com>",
                "subject": "Rajesh and 3 others viewed your profile this week",
                "timestamp": since_datetime + datetime.timedelta(hours=2),
                "body_snippet": "Hi there,\n\nSee who's looking at your profile on LinkedIn: Rajesh Kumar (Data Scientist at ABC), Sneha Patil (Recruiter), and 2 others viewed your profile. Upgrade to Premium to see their full details and unlock search insights."
            },
            {
                "gmail_message_id": "mock_msg_005",
                "sender": "FlyRank AI Systems <dev-team@flyrank.ai>",
                "subject": "[GitHub] Pull Request #14: Assigned you for code review on 'morning-digest-service'",
                "timestamp": since_datetime + datetime.timedelta(hours=3),
                "body_snippet": "FlyRank AI github system: git-bot assigned user @asp31 to review Pull Request #14: 'feat: add database caching mechanisms'. Please review the changes, perform lint tests, and approve or request changes before today's release."
            },
            {
                "gmail_message_id": "mock_msg_006",
                "sender": "Amazon.in <auto-confirm@amazon.in>",
                "subject": "Your Amazon.in order #408-119283-99182 has shipped!",
                "timestamp": since_datetime + datetime.timedelta(hours=4),
                "body_snippet": "Hello,\n\nGood news! Your package containing 'Ergonomic Wireless Mouse' has been shipped by seller Cloudtail and will arrive today, July 1st, by 9:00 PM. You can track your package details using the link below. Thank you for shopping on Amazon!"
            },
            {
                "gmail_message_id": "mock_msg_007",
                "sender": "Rahul Sharma <rahul.sharma99@gmail.com>",
                "subject": "DBMS Project Documents and PPT final draft",
                "timestamp": since_datetime + datetime.timedelta(hours=5),
                "body_snippet": "Hey buddy, here are the DBMS project documents and the presentation PPT we need to present on Monday. I have completed the schema diagram and normalization sections. Please check it over and let me know if we need to edit anything before submitting."
            },
            {
                "gmail_message_id": "mock_msg_008",
                "sender": "GitHub Newsletter <newsletters@github.com>",
                "subject": "GitHub Universe 2026: Keynotes, sessions, and early-bird tickets",
                "timestamp": since_datetime + datetime.timedelta(hours=6),
                "body_snippet": "Welcome to GitHub Universe! This year we are bringing together the world's developers to explore AI integrations, secure pipelines, and developer workflows. Register now to save 20% on early-bird tickets."
            },
            {
                "gmail_message_id": "mock_msg_009",
                "sender": "State Bank Alerts <security@sbi.co.in>",
                "subject": "One-Time Password (OTP) for online banking transaction",
                "timestamp": since_datetime + datetime.timedelta(hours=7),
                "body_snippet": "A secure request has been made to transfer Rs. 5,000 from account ending in 9812. Your One-Time Password (OTP) is 782193. This OTP is valid for 5 minutes. Do not share your OTP with anyone, including bank representatives."
            },
            {
                "gmail_message_id": "mock_msg_010",
                "sender": "Swiggy Offers <marketing@swiggy.com>",
                "subject": "Craving Dessert? Get Rs. 75 off on cupcakes and ice-cream!",
                "timestamp": since_datetime + datetime.timedelta(hours=8),
                "body_snippet": "Indulge your sweet tooth! Swiggy offers sweet deals. Save Rs. 75 on orders above Rs. 299. Explore nearby bakeries and ice cream parlors now."
            }
        ]
        
        # Filter mock data to only return messages that fall strictly after since_datetime
        # (Though we generated them to be after since_datetime, this maintains safety)
        return [m for m in mock_data if m["timestamp"] > since_datetime]
