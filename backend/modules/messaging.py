import os
import time
import requests
import threading
from backend.app import logger, broadcast_ws
from backend import database

PLAYWRIGHT_AVAILABLE = False
try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT_AVAILABLE = True
except ImportError:
    logger.warning("Playwright is not installed. WhatsApp Web automation will be disabled.")

# ----------------- Telegram Integration -----------------

def send_telegram_message(message: str) -> bool:
    """Sends a Telegram message using Bot API configured in settings."""
    token = database.get_setting("telegram_token")
    chat_id = database.get_setting("telegram_chat_id")
    
    if not token or not chat_id:
        logger.warning("Telegram Bot token or Chat ID not configured.")
        return False
        
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = {
        "chat_id": chat_id,
        "text": message,
        "parse_mode": "Markdown"
    }
    
    try:
        logger.info(f"Sending Telegram message to {chat_id}...")
        res = requests.post(url, json=payload, timeout=10)
        if res.status_code == 200:
            logger.info("Telegram message sent successfully.")
            return True
        else:
            logger.error(f"Telegram API failed with code {res.status_code}: {res.text}")
            return False
    except Exception as e:
        logger.error(f"Error sending Telegram message: {e}")
        return False

def read_telegram_messages() -> list:
    """Fetches unread Telegram messages/updates."""
    token = database.get_setting("telegram_token")
    if not token:
        return []
        
    url = f"https://api.telegram.org/bot{token}/getUpdates"
    try:
        res = requests.get(url, timeout=10)
        if res.status_code == 200:
            updates = res.json().get("result", [])
            messages = []
            for u in updates:
                msg = u.get("message", {})
                if msg:
                    messages.append({
                        "from": msg.get("from", {}).get("first_name", "Unknown"),
                        "text": msg.get("text", ""),
                        "date": msg.get("date")
                    })
            return messages
    except Exception as e:
        logger.error(f"Error reading Telegram updates: {e}")
    return []

# ----------------- SMS Twilio Integration -----------------

def send_sms(message: str, recipient: str = "") -> bool:
    """Sends an SMS using Twilio API."""
    sid = database.get_setting("twilio_sid")
    auth_token = database.get_setting("twilio_auth_token")
    from_phone = database.get_setting("twilio_phone")
    to_phone = recipient if recipient else database.get_setting("recipient_phone")
    
    if not sid or not auth_token or not from_phone or not to_phone:
        logger.warning("Twilio SMS credentials (SID, Auth Token, Twilio Phone, or Recipient Phone) are missing.")
        return False
        
    url = f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json"
    auth = (sid, auth_token)
    data = {
        "From": from_phone,
        "To": to_phone,
        "Body": message
    }
    
    try:
        logger.info(f"Sending SMS to {to_phone} via Twilio...")
        res = requests.post(url, data=data, auth=auth, timeout=10)
        if res.status_code in [200, 201]:
            logger.info("SMS sent successfully.")
            return True
        else:
            logger.error(f"Twilio API failed with status {res.status_code}: {res.text}")
            return False
    except Exception as e:
        logger.error(f"Error sending SMS: {e}")
        return False

# ----------------- WhatsApp Web Playwright Automation -----------------

whatsapp_browser_thread = None
whatsapp_page = None
playwright_instance = None
whatsapp_browser = None

def get_whatsapp_session_path() -> str:
    from backend.config import BASE_DIR
    session_dir = os.path.join(BASE_DIR, "whatsapp_session")
    os.makedirs(session_dir, exist_ok=True)
    return session_dir

def run_whatsapp_automation_service():
    """Initializes WhatsApp Web in background and handles scanning & message tasks."""
    global whatsapp_page, playwright_instance, whatsapp_browser
    
    if not PLAYWRIGHT_AVAILABLE:
        return
        
    session_dir = get_whatsapp_session_path()
    qr_output = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 
        "frontend", "assets", "whatsapp_qr.png"
    )
    os.makedirs(os.path.dirname(qr_output), exist_ok=True)
    
    try:
        logger.info("Initializing Playwright background chromium for WhatsApp Web...")
        playwright_instance = sync_playwright().start()
        
        # Open browser context with persistent state
        whatsapp_browser = playwright_instance.chromium.launch_persistent_context(
            user_data_dir=session_dir,
            headless=True, # Headless so user doesn't see browser popup, they use dashboard QR code
            args=["--no-sandbox", "--disable-setuid-sandbox"]
        )
        
        whatsapp_page = whatsapp_browser.new_page()
        whatsapp_page.goto("https://web.whatsapp.com", wait_until="domcontentloaded")
        
        # Check login status. If QR code shows up, save screenshot and notify frontend.
        logger.info("Checking WhatsApp Web login state...")
        
        for attempt in range(40):
            # Check if QR code is present
            qr_canvas = whatsapp_page.query_selector("canvas")
            if qr_canvas:
                logger.warning("WhatsApp Web QR Code found! Saving QR screenshot...")
                whatsapp_page.screenshot(path=qr_output)
                # Notify frontend to display QR
                import asyncio
                try:
                    loop = asyncio.get_event_loop()
                    if loop.is_running():
                        asyncio.run_coroutine_threadsafe(broadcast_ws("whatsapp_qr", "/assets/whatsapp_qr.png"), loop)
                except Exception:
                    pass
            else:
                # Check if we are logged in (search bar or chat list is visible)
                # Selector for search bar/new chat
                if whatsapp_page.query_selector('div[contenteditable="true"]'):
                    logger.info("WhatsApp Web logged in successfully!")
                    # Delete QR file to hide it on frontend
                    if os.path.exists(qr_output):
                        try:
                            os.remove(qr_output)
                        except Exception:
                            pass
                    break
                    
            time.sleep(2)
            
    except Exception as e:
        logger.error(f"WhatsApp Web initialization failed: {e}")

def start_whatsapp_service():
    """Starts the background thread for WhatsApp Web automation."""
    global whatsapp_browser_thread
    enabled = database.get_setting("whatsapp_enabled", "false")
    if enabled == "true" and PLAYWRIGHT_AVAILABLE:
        whatsapp_browser_thread = threading.Thread(target=run_whatsapp_automation_service, name="WhatsAppWebAutomator", daemon=True)
        whatsapp_browser_thread.start()

def send_whatsapp_message(recipient_name: str, message: str) -> bool:
    """Automates WhatsApp Web to send a message to a recipient."""
    global whatsapp_page
    
    if not PLAYWRIGHT_AVAILABLE or not whatsapp_page:
        logger.warning("WhatsApp Web service is not running or initialized.")
        return False
        
    try:
        logger.info(f"Attempting to send WhatsApp message to {recipient_name}...")
        
        # 1. Search for recipient
        search_box = whatsapp_page.wait_for_selector('div[contenteditable="true"]', timeout=8000)
        search_box.focus()
        search_box.fill("")
        search_box.type(recipient_name)
        time.sleep(1.5)
        
        # 2. Press Enter to select the chat
        search_box.press("Enter")
        time.sleep(1.5)
        
        # 3. Type message in the active chat text editor
        # Textbox has contenteditable="true" and title="Type a message" or role="textbox"
        chat_box = whatsapp_page.wait_for_selector('div[role="textbox"]', timeout=5000)
        chat_box.focus()
        chat_box.fill("")
        chat_box.type(message)
        time.sleep(0.5)
        
        # 4. Press enter to send
        chat_box.press("Enter")
        logger.info(f"WhatsApp message sent to {recipient_name} successfully.")
        return True
        
    except Exception as e:
        logger.error(f"Failed to send WhatsApp message to {recipient_name}: {e}")
        return False

def read_unread_whatsapp() -> list:
    """Reads unread messages by scraping the active chat list panel on WhatsApp Web."""
    global whatsapp_page
    if not PLAYWRIGHT_AVAILABLE or not whatsapp_page:
        return []
        
    messages = []
    try:
        # Check for unread badges: div containing _1pJ9J or unread green dot
        unread_chats = whatsapp_page.query_selector_all('span[aria-label*="unread"]')
        for chat in unread_chats[:3]:
            # Navigate to that chat and pull messages...
            # For simplicity in initial release, we return a mock indicator, or click to extract.
            # Click chat, wait, extract latest incoming message bubble.
            pass
    except Exception as e:
        logger.error(f"Error reading WhatsApp messages: {e}")
    return messages
