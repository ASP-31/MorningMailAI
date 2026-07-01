import os
import datetime
import requests
from typing import Dict, Any, Optional
from app.utils.config import settings
from app.utils.logger import logger

class WhatsAppService:
    """Service to handle WhatsApp digest transmissions (official Cloud API and Simulator)."""

    def __init__(self):
        self.provider = settings.WHATSAPP_PROVIDER.lower()
        self.token = settings.WHATSAPP_TOKEN
        self.phone_number_id = settings.WHATSAPP_PHONE_NUMBER_ID
        self.recipient_number = settings.WHATSAPP_RECIPIENT_NUMBER
        
        # Ensure simulator log directory exists
        os.makedirs("logs", exist_ok=True)
        self.simulator_log_path = "logs/whatsapp_messages.txt"

    def send_digest(self, content: str) -> bool:
        """Sends the digest text via the configured WhatsApp provider."""
        if self.provider == "simulator" or not (self.token and self.phone_number_id and self.recipient_number):
            logger.info("WhatsApp Cloud API not fully configured. Using WhatsApp Simulator Mode.")
            return self._send_simulated(content)
        else:
            return self._send_cloud(content)

    def _send_cloud(self, content: str) -> bool:
        """Transmits the message via Meta's WhatsApp Cloud API."""
        url = f"https://graph.facebook.com/v20.0/{self.phone_number_id}/messages"
        headers = {
            "Authorization": f"Bearer {self.token}",
            "Content-Type": "application/json"
        }
        
        # Format recipient number to strip symbols (+, spaces, hyphens)
        clean_recipient = "".join(char for char in self.recipient_number if char.isdigit())
        
        # Payload for a simple free-text WhatsApp message
        # Note: In production, to send free-text messages, the recipient must have 
        # messaged your business phone number within the last 24 hours.
        # Otherwise, you should use a WhatsApp approved Template message.
        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": clean_recipient,
            "type": "text",
            "text": {
                "preview_url": False,
                "body": content
            }
        }
        
        try:
            logger.info(f"Sending WhatsApp digest to {clean_recipient} via Cloud API...")
            response = requests.post(url, json=payload, headers=headers, timeout=15)
            response_json = response.json()
            
            if response.status_code == 200:
                logger.info(f"WhatsApp digest successfully delivered via Cloud API. Message ID: {response_json.get('messages', [{}])[0].get('id')}")
                return True
            else:
                logger.error(f"WhatsApp Cloud API error (Status {response.status_code}): {response.text}")
                # Log a suggestion for template fallback or session verification
                logger.error("Helpful hint: Verify that the recipient has messaged your number in the last 24 hours (session window) or verify token permissions.")
                return False
        except Exception as e:
            logger.error(f"Failed to transmit message via WhatsApp Cloud API: {e}", exc_info=True)
            return False

    def _send_simulated(self, content: str) -> bool:
        """Simulates WhatsApp sending by writing the payload to a local text log."""
        timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        separator = "=" * 50
        
        log_entry = f"{separator}\n[SIMULATED WHATSAPP TRANSMISSION - {timestamp}]\nTo: {self.recipient_number or 'Unconfigured Recipient'}\n{separator}\n{content}\n{separator}\n\n"
        
        try:
            with open(self.simulator_log_path, "a", encoding="utf-8") as f:
                f.write(log_entry)
            logger.info(f"Simulated WhatsApp message written to {self.simulator_log_path}.")
            return True
        except Exception as e:
            logger.error(f"Failed to write to WhatsApp simulator log: {e}", exc_info=True)
            return False

    def get_last_simulated_message(self) -> Optional[str]:
        """Reads the last simulated message from the log file (useful for frontend dashboard)."""
        if not os.path.exists(self.simulator_log_path):
            return None
            
        try:
            with open(self.simulator_log_path, "r", encoding="utf-8") as f:
                content = f.read()
            
            # Split by separator
            parts = content.split("=" * 50)
            if len(parts) >= 4:
                # The message content is between the 2nd and 3rd separator of the last block
                # Each block has: 1) empty/prev, 2) [header], 3) [content], 4) [empty]
                # Let's clean up and get the last complete message content
                for i in range(len(parts) - 2, 0, -1):
                    if "[SIMULATED WHATSAPP TRANSMISSION" in parts[i-1]:
                        return parts[i].strip()
            return None
        except Exception as e:
            logger.error(f"Failed to read from WhatsApp simulator log: {e}")
            return None
