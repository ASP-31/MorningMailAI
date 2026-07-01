import pytest
from datetime import datetime, date
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.models.db_models import Base, User, UserPreference, ProcessedEmail
from app.database import repository
from app.services.ai_service import AIService

# Set up an in-memory SQLite database for test suites
TEST_DATABASE_URL = "sqlite:///:memory:"
engine = create_engine(TEST_DATABASE_URL, connect_args={"check_same_thread": False})
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


@pytest.fixture(scope="function")
def db_session():
    """Fixture that initializes the test database structure and yields a session."""
    Base.metadata.create_all(bind=engine)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)


def test_get_or_create_user(db_session):
    """Verifies that a user is successfully fetched or created with default settings."""
    email = "test@example.com"
    
    # User shouldn't exist initially
    user = db_session.query(User).filter(User.email == email).first()
    assert user is None
    
    # Create user
    user = repository.get_or_create_user(db_session, email)
    assert user.id is not None
    assert user.email == email
    
    # Ensure default preferences are attached
    pref = repository.get_user_preferences(db_session, user.id)
    assert pref is not None
    assert pref.digest_time == "07:00"
    assert pref.timezone == "Asia/Kolkata"
    assert pref.ai_provider == "gemini"


def test_update_preferences(db_session):
    """Verifies updating user preferences columns."""
    user = repository.get_or_create_user(db_session, "user@test.com")
    
    updates = {
        "digest_time": "09:30",
        "timezone": "America/New_York",
        "ai_provider": "openai",
        "ai_model": "gpt-4o-mini",
        "include_weather": False,
        "weather_location": "New York"
    }
    
    pref = repository.update_user_preferences(db_session, user.id, updates)
    assert pref is not None
    assert pref.digest_time == "09:30"
    assert pref.timezone == "America/New_York"
    assert pref.ai_provider == "openai"
    assert pref.ai_model == "gpt-4o-mini"
    assert pref.include_weather is False
    assert pref.weather_location == "New York"


def test_mute_senders(db_session):
    """Verifies that muting and unmuting email addresses updates the lists correctly."""
    user = repository.get_or_create_user(db_session, "mute@test.com")
    
    # Mute first sender
    mutes = repository.add_muted_sender(db_session, user.id, "spam@spammy.com")
    assert "spam@spammy.com" in mutes
    
    # Mute second sender
    mutes = repository.add_muted_sender(db_session, user.id, "swiggy.com")
    assert "swiggy.com" in mutes
    assert len(mutes) == 2
    
    # Remove mute
    mutes = repository.remove_muted_sender(db_session, user.id, "spam@spammy.com")
    assert "spam@spammy.com" not in mutes
    assert "swiggy.com" in mutes
    assert len(mutes) == 1


def test_heuristic_ai_classification():
    """Verifies the heuristic simulated classification acts accurately on sample keywords."""
    ai = AIService(provider="simulated", model="heuristics")
    
    # 1. Test career keyword trigger
    email_career = ai.classify_email(
        sender="HR Team <hr@abccorp.com>",
        subject="Interview invitation for Software Intern Role",
        body_snippet="Hi applicant, we'd like to schedule your first round of technical interview this Friday.",
        timestamp=datetime.utcnow()
    )
    assert email_career["important"] is True
    assert email_career["category"] == "Career"
    assert email_career["priority"] == "High"
    assert email_career["action_required"] is True

    # 2. Test promotional keyword trigger
    email_promo = ai.classify_email(
        sender="Swiggy Sweet Deals <deals@swiggy.com>",
        subject="Get 50% off on your first meal this afternoon!",
        body_snippet="Hungry? Save huge on desserts and pizzas at your favorite restaurant using code SWEET50.",
        timestamp=datetime.utcnow()
    )
    assert email_promo["important"] is False
    assert email_promo["category"] == "Promotion"
    assert "heuristic" in email_promo["reason"].lower()

    # 3. Test security alert trigger
    email_security = ai.classify_email(
        sender="Google Account Security <no-reply@google.com>",
        subject="Verification OTP for login request",
        body_snippet="Your Google account one-time password code is 881293. This code expires in 2 minutes.",
        timestamp=datetime.utcnow()
    )
    assert email_security["important"] is True
    assert email_security["category"] == "Security"
    assert email_security["priority"] == "High"
    assert email_security["action_required"] is True


def test_mute_rules_precedence(db_session):
    """Verifies that muted senders skip AI calls entirely and return a standard muted response."""
    ai = AIService(provider="simulated", model="heuristics")
    
    # Sender matches mute list
    res = ai.classify_email(
        sender="newsletters@medium.com",
        subject="Interesting programming articles for this week",
        body_snippet="Here is your daily digest of medium articles...",
        timestamp=datetime.utcnow(),
        muted_senders=["medium.com"]
    )
    assert res["important"] is False
    assert res["category"] == "Muted"
    assert "medium.com" in res["reason"]
