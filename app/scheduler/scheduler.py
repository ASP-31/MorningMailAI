from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from sqlalchemy.orm import Session
import pytz

from app.utils.logger import logger
from app.database import repository

# Initialize global AsyncIOScheduler
scheduler = AsyncIOScheduler()


def run_digest_task(user_id: int):
    """
    Executed by the background scheduler. 
    Retrieves database context, processes emails, and delivers digest.
    """
    # Import locally to prevent circular dependencies
    from app.database.connection import get_db_context
    from app.services.digest_orchestrator import DigestOrchestrator

    logger.info(f"Cron trigger fired background task for user_id: {user_id}")
    
    with get_db_context() as db:
        try:
            orchestrator = DigestOrchestrator()
            result = orchestrator.run_digest_flow(db, user_id)
            logger.info(f"Background digest task completed successfully: {result['status']}")
        except Exception as e:
            logger.error(f"Error executing background daily digest: {e}", exc_info=True)


def reschedule_digest_job(db: Session, user_id: int):
    """
    Configures or updates the daily cron schedule for a specific user.
    Reads setting value from DB and updates APScheduler dynamically.
    """
    pref = repository.get_user_preferences(db, user_id)
    if not pref:
        logger.warning(f"Could not reschedule job: User preferences not found for user {user_id}.")
        return

    time_str = pref.digest_time or "07:00"
    tz_str = pref.timezone or "Asia/Kolkata"
    job_id = f"daily_digest_{user_id}"

    # Parse HH:MM
    try:
        hour, minute = map(int, time_str.split(":"))
    except ValueError:
        logger.error(f"Invalid digest time format '{time_str}'. Defaulting schedule to 07:00.")
        hour, minute = 7, 0

    # Ensure timezone is valid, fallback to UTC if error
    try:
        tz = pytz.timezone(tz_str)
    except pytz.UnknownTimeZoneError:
        logger.error(f"Unknown timezone '{tz_str}'. Defaulting to UTC.")
        tz = pytz.utc
        tz_str = "UTC"

    # Remove existing job if it exists to refresh the schedule
    if scheduler.get_job(job_id):
        scheduler.remove_job(job_id)
        logger.info(f"Removed existing scheduled job '{job_id}' for reschedule.")

    # Schedule cron trigger
    trigger = CronTrigger(hour=hour, minute=minute, timezone=tz)
    
    scheduler.add_job(
        run_digest_task,
        trigger=trigger,
        args=[user_id],
        id=job_id,
        name=f"Daily Digest Job for User {user_id}",
        replace_existing=True
    )
    
    logger.info(f"Configured scheduled job '{job_id}' to run daily at {time_str} ({tz_str}).")


def start_scheduler():
    """Starts the background scheduler daemon."""
    if not scheduler.running:
        scheduler.start()
        logger.info("APScheduler background service started successfully.")


def stop_scheduler():
    """Stops the background scheduler daemon."""
    if scheduler.running:
        scheduler.shutdown(wait=False)
        logger.info("APScheduler background service stopped.")
