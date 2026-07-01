from pydantic_settings import BaseSettings
from typing import Optional

class Settings(BaseSettings):
    # Server Settings
    HOST: str = "0.0.0.0"
    PORT: int = 8000
    SECRET_KEY: str = "a3c9e6f21786cdabfef89e24bcf081ab"

    # Database
    DATABASE_URL: str = "sqlite:///./morningmail.db"

    # Gmail OAuth
    GMAIL_CLIENT_ID: Optional[str] = None
    GMAIL_CLIENT_SECRET: Optional[str] = None
    GMAIL_REDIRECT_URI: str = "http://localhost:8000/api/auth/gmail/callback"

    # AI Provider settings
    DEFAULT_AI_PROVIDER: str = "gemini"
    DEFAULT_AI_MODEL: str = "gemini-1.5-flash"
    GEMINI_API_KEY: Optional[str] = None
    OPENAI_API_KEY: Optional[str] = None

    # WhatsApp Cloud API settings
    WHATSAPP_PROVIDER: str = "simulator"  # "simulator" or "cloud"
    WHATSAPP_TOKEN: Optional[str] = None
    WHATSAPP_PHONE_NUMBER_ID: Optional[str] = None
    WHATSAPP_RECIPIENT_NUMBER: Optional[str] = None

    # Scheduler and defaults
    DIGEST_TIME: str = "07:00"
    DEFAULT_TIMEZONE: str = "Asia/Kolkata"

    # Weather API
    ENABLE_WEATHER: bool = True
    WEATHER_LOCATION: str = "Mumbai"
    OPENWEATHERMAP_API_KEY: Optional[str] = None

    class Config:
        env_file = ".env"
        extra = "ignore"

settings = Settings()
