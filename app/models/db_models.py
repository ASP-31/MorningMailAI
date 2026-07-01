import datetime
from sqlalchemy import (
    Column,
    Integer,
    String,
    Boolean,
    Text,
    DateTime,
    Date,
    ForeignKey,
)
from sqlalchemy.orm import declarative_base, relationship

Base = declarative_base()

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, autoincrement=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    # Relationships
    preferences = relationship("UserPreference", back_populates="user", uselist=False, cascade="all, delete-orphan")
    processed_emails = relationship("ProcessedEmail", back_populates="user", cascade="all, delete-orphan")
    digest_history = relationship("DigestHistory", back_populates="user", cascade="all, delete-orphan")


class UserPreference(Base):
    __tablename__ = "user_preferences"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    
    # Scheduler & Timezone Settings
    digest_time = Column(String(10), default="07:00", nullable=False)  # HH:MM format
    timezone = Column(String(100), default="Asia/Kolkata", nullable=False)
    
    # WhatsApp Details
    whatsapp_number = Column(String(50), nullable=True)
    
    # Gmail OAuth Token Data (stored as JSON string or encrypted text)
    gmail_credentials = Column(Text, nullable=True)
    
    # Mute List (JSON list of emails or domains, e.g. ["newsletter@example.com", "swiggy.com"])
    muted_senders = Column(Text, default="[]", nullable=False)
    
    # Custom feedback rule list (JSON list of override rules)
    feedback_rules = Column(Text, default="[]", nullable=False)
    
    # AI Settings
    ai_provider = Column(String(50), default="gemini", nullable=False)
    ai_model = Column(String(100), default="gemini-1.5-flash", nullable=False)
    
    # Weather Settings
    include_weather = Column(Boolean, default=True, nullable=False)
    weather_location = Column(String(100), default="Mumbai", nullable=False)

    # Relationships
    user = relationship("User", back_populates="preferences")


class ProcessedEmail(Base):
    __tablename__ = "processed_emails"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    
    # Gmail-specific identifier
    gmail_message_id = Column(String(100), unique=True, index=True, nullable=False)
    
    # Email Metadata
    sender = Column(String(255), index=True, nullable=False)
    subject = Column(String(555), nullable=False)
    timestamp = Column(DateTime, nullable=False)
    body_snippet = Column(Text, nullable=False)
    
    # AI Classification Results
    important = Column(Boolean, index=True, nullable=False)
    priority = Column(String(50), default="Low", nullable=False)
    category = Column(String(100), default="Uncategorized", nullable=False)
    summary = Column(Text, nullable=True)
    action_required = Column(Boolean, default=False, nullable=False)
    deadline = Column(Date, nullable=True)
    reason = Column(Text, nullable=True)  # Populated if important is False
    
    # Feedback tracking
    user_feedback = Column(String(50), nullable=True)  # "thumbs_up", "thumbs_down", "muted"
    
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    # Relationships
    user = relationship("User", back_populates="processed_emails")


class DigestHistory(Base):
    __tablename__ = "digest_history"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    
    sent_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)
    status = Column(String(50), default="success", nullable=False)  # "success", "failed"
    
    total_emails_processed = Column(Integer, default=0, nullable=False)
    important_count = Column(Integer, default=0, nullable=False)
    unimportant_count = Column(Integer, default=0, nullable=False)
    
    digest_content = Column(Text, nullable=False)
    error_message = Column(Text, nullable=True)

    # Relationships
    user = relationship("User", back_populates="digest_history")


class AIClassificationCache(Base):
    __tablename__ = "ai_classification_cache"

    id = Column(Integer, primary_key=True, autoincrement=True)
    email_hash = Column(String(64), unique=True, index=True, nullable=False)  # SHA-256 hash
    classification_json = Column(Text, nullable=False)  # Cached JSON result
    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)
