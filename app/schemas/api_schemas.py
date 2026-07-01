from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from datetime import datetime, date

class PreferenceUpdate(BaseModel):
    digest_time: Optional[str] = Field(None, description="HH:MM format daily trigger time")
    timezone: Optional[str] = Field(None, description="Olson timezone string e.g. Asia/Kolkata")
    whatsapp_number: Optional[str] = Field(None, description="Target phone number with country code")
    ai_provider: Optional[str] = Field(None, description="'gemini' or 'openai'")
    ai_model: Optional[str] = Field(None, description="Model identifier e.g. gemini-1.5-flash")
    include_weather: Optional[bool] = Field(None, description="Whether to include daily weather report")
    weather_location: Optional[str] = Field(None, description="Target city for weather report")

class MuteRequest(BaseModel):
    sender: str = Field(..., description="Email or domain string to mute")

class RuleOverride(BaseModel):
    type: str = Field(..., description="Field type: 'sender', 'subject', or 'body'")
    pattern: str = Field(..., description="Substring pattern to search for")
    action: str = Field(..., description="Target action: 'important' or 'unimportant'")

class FeedbackRequest(BaseModel):
    feedback: str = Field(..., description="User feedback type: 'thumbs_up', 'thumbs_down', or 'muted'")

# Response Schemas for clean representation
class EmailResponse(BaseModel):
    id: int
    gmail_message_id: str
    sender: str
    subject: str
    timestamp: datetime
    body_snippet: str
    important: bool
    priority: str
    category: str
    summary: Optional[str] = None
    action_required: bool
    deadline: Optional[date] = None
    reason: Optional[str] = None
    user_feedback: Optional[str] = None

    class Config:
        from_attributes = True

class DigestHistoryResponse(BaseModel):
    id: int
    sent_at: datetime
    status: str
    total_emails_processed: int
    important_count: int
    unimportant_count: int
    digest_content: str
    error_message: Optional[str] = None

    class Config:
        from_attributes = True
