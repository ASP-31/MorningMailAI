import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.utils.config import settings
from app.utils.logger import logger
from app.database import connection, repository
from app.api import auth, preferences, emails, digests
from app.scheduler import scheduler

# Initialize FastAPI App
app = FastAPI(
    title="MorningMail AI API",
    description="Intelligent Daily Email Digest with LLM Classification and WhatsApp Delivery",
    version="1.0.0"
)

# Configure CORS for development
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include API Routers
app.include_router(auth.router)
app.include_router(preferences.router)
app.include_router(emails.router)
app.include_router(digests.router)


@app.on_event("startup")
def on_startup():
    """Application startup event handler. Sets up databases and starts scheduler."""
    logger.info("Starting MorningMail AI Application...")
    
    # 1. Initialize DB tables
    connection.init_db()
    
    # 2. Setup default user and schedule jobs
    with connection.get_db_context() as db:
        try:
            # Create our default user (if not exists)
            user = repository.get_or_create_user(db, "default@morningmail.ai")
            
            # Start background scheduler
            scheduler.start_scheduler()
            
            # Initialize digest cron schedule from stored settings
            scheduler.reschedule_digest_job(db, user.id)
            logger.info("Application startup tasks completed successfully.")
        except Exception as e:
            logger.error(f"Error during startup preferences initialization: {e}", exc_info=True)


@app.on_event("shutdown")
def on_shutdown():
    """Application shutdown event handler. Stops background scheduler."""
    logger.info("Stopping MorningMail AI Application...")
    scheduler.stop_scheduler()


# Serve static web dashboard files
# Create static directory if it doesn't exist
static_dir = os.path.join(os.path.dirname(__file__), "static")
os.makedirs(static_dir, exist_ok=True)

# Mount the static files router to serve the single page dashboard
app.mount("/", StaticFiles(directory=static_dir, html=True), name="static")
