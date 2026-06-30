import time
import datetime
from backend.app import logger, broadcast_ws
from backend import database
from backend.modules import voice

def parse_datetime(dt_str: str) -> datetime.datetime:
    """Attempts to parse various datetime string formats into datetime object."""
    dt_str = dt_str.strip()
    for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M"):
        try:
            return datetime.datetime.strptime(dt_str[:16], fmt[:16])
        except ValueError:
            continue
    raise ValueError(f"Datetime '{dt_str}' does not match any expected formats.")

def calculate_next_time(current_run: datetime.datetime, interval: str) -> datetime.datetime:
    """Calculates the next run datetime based on recurring interval."""
    val = interval.lower().strip()
    if val == "daily":
        return current_run + datetime.timedelta(days=1)
    elif val == "weekly":
        return current_run + datetime.timedelta(weeks=1)
    elif val.startswith("every "):
        # E.g. "every 2 hours" or "every 30 minutes"
        parts = val.split()
        if len(parts) >= 3:
            try:
                amount = int(parts[1])
                unit = parts[2].rstrip('s')
                if unit == "hour":
                    return current_run + datetime.timedelta(hours=amount)
                elif unit == "minute":
                    return current_run + datetime.timedelta(minutes=amount)
                elif unit == "day":
                    return current_run + datetime.timedelta(days=amount)
            except Exception:
                pass
    # Default fallback: add 1 day if unrecognized
    return current_run + datetime.timedelta(days=1)

def check_and_trigger_reminders():
    """Fetches pending reminders, fires expired ones, and schedules recurring instances."""
    now = datetime.datetime.now()
    active_rems = database.get_active_reminders()
    
    for rem in active_rems:
        try:
            run_dt = parse_datetime(rem['run_time'])
            
            if now >= run_dt:
                # 1. Trigger the reminder!
                logger.info(f"Reminder Alert Triggered! ID: {rem['id']} - Message: '{rem['message']}'")
                
                # Update status immediately to prevent double firing
                database.update_reminder_status(rem['id'], "Triggered")
                
                # Send WebSocket alert to UI
                import asyncio
                try:
                    loop = asyncio.get_event_loop()
                    if loop.is_running():
                        asyncio.run_coroutine_threadsafe(broadcast_ws("reminder_alert", rem['message']), loop)
                except Exception:
                    pass
                
                # Speak the reminder aloud
                voice.speak(f"Reminder: {rem['message']}")
                
                # 2. Re-schedule if recurring
                if rem['interval']:
                    next_dt = calculate_next_time(run_dt, rem['interval'])
                    next_dt_str = next_dt.strftime("%Y-%m-%dT%H:%M:%S")
                    database.add_reminder(rem['message'], next_dt_str, rem['interval'])
                    logger.info(f"Rescheduled recurring reminder for {next_dt_str} ({rem['interval']})")
                    
        except Exception as e:
            logger.error(f"Error processing reminder ID {rem['id']}: {e}")

def start_scheduler(stop_checker):
    """Background scheduler loop checking reminders periodically."""
    logger.info("Scheduler thread started.")
    while not stop_checker():
        try:
            check_and_trigger_reminders()
            
            # Scans calendar for birthdays once a day (checked via automation module)
            from backend.modules.automation import check_daily_birthdays
            check_daily_birthdays()
            
        except Exception as e:
            logger.error(f"Error in scheduler main loop iteration: {e}")
            
        time.sleep(12) # Check every 12 seconds
        
    logger.info("Scheduler thread stopped.")
