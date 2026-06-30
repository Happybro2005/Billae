import os
import sys

# Add workspace root to sys.path so modules can be imported using absolute imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import uvicorn
import threading
import time
import logging
from backend.config import Config
from backend.database import init_db
from backend.app import logger

# Global flags for thread management
stop_threads = False

def run_wakeword_listener():
    """Wrapper to run the wake-word listener in a background thread."""
    from backend.modules.wakeword import start_listening
    logger.info("Starting background wake-word listener thread...")
    try:
        start_listening(lambda: stop_threads)
    except Exception as e:
        logger.error(f"Error in wake-word listener: {e}")

def run_scheduler():
    """Wrapper to run the reminders and birthdays automation scheduler."""
    from backend.modules.reminders import start_scheduler
    logger.info("Starting background scheduler thread...")
    try:
        start_scheduler(lambda: stop_threads)
    except Exception as e:
        logger.error(f"Error in scheduler: {e}")

def main():
    global stop_threads
    
    # Create logs directory if needed
    os.makedirs(os.path.join(os.path.dirname(os.path.abspath(__file__)), "logs"), exist_ok=True)
    
    # 1. Initialize SQLite Database
    logger.info("Initializing SQLite database...")
    init_db()
    
    # 2. Start Background Threads
    wakeword_thread = threading.Thread(target=run_wakeword_listener, name="WakeWordListener", daemon=True)
    scheduler_thread = threading.Thread(target=run_scheduler, name="ReminderScheduler", daemon=True)
    
    wakeword_thread.start()
    scheduler_thread.start()
    
    # 3. Start FastAPI Server
    logger.info(f"Starting Billae web server at http://{Config.HOST}:{Config.PORT}...")
    try:
        uvicorn.run("backend.app:app", host=Config.HOST, port=Config.PORT, log_level="info", reload=False)
    except KeyboardInterrupt:
        logger.info("Keyboard interrupt received. Shutting down...")
    finally:
        # Signal background threads to exit
        stop_threads = True
        logger.info("Waiting for background threads to terminate...")
        wakeword_thread.join(timeout=2.0)
        scheduler_thread.join(timeout=2.0)
        logger.info("Shutdown complete. Goodbye!")

if __name__ == "__main__":
    main()
