import datetime
from backend.app import logger
from backend import database
from backend.modules import voice, calendar, messaging, memory

# Keep track of last scan date (YYYY-MM-DD) to run only once per day
last_birthday_scan_date = ""

def check_daily_birthdays():
    """Scans Google Calendar for birthdays and orchestrates automatic wishing."""
    global last_birthday_scan_date
    today_str = datetime.date.today().strftime("%Y-%m-%d")
    
    if last_birthday_scan_date == today_str:
        return
        
    last_birthday_scan_date = today_str
    logger.info(f"Running daily birthday calendar check for {today_str}...")
    
    enabled = database.get_setting("birthday_wishes_enabled", "false")
    if enabled != "true":
        return
        
    # Fetch today's calendar events
    events = calendar.get_calendar_events("today")
    
    for event in events:
        summary = event['summary'].lower()
        if "birthday" in summary or "b'day" in summary:
            # Extract name, e.g. "Rahul's Birthday" -> "Rahul"
            name = extract_name_from_birthday_title(event['summary'])
            logger.info(f"Birthday detected for '{name}'!")
            
            # Check if wish already sent this year
            year = datetime.date.today().year
            sent_key = f"birthday_sent_{name.lower()}_{year}"
            if database.get_memory(sent_key) == "true":
                logger.info(f"Birthday wish already sent to {name} for the year {year}. Skipping.")
                continue
                
            # Handle wishing process
            handle_birthday_wishing(name, sent_key)

def extract_name_from_birthday_title(title: str) -> str:
    """Extracts contact name from standard calendar event titles."""
    # E.g. "Rahul's Birthday", "Birthday: Rohan", "Aman Bday"
    t = title.lower()
    for clean in ["'s birthday", "s birthday", "birthday:", "birthday -", "birthday", "bday", "b'day"]:
        t = t.replace(clean, "")
    return t.strip().title()

def handle_birthday_wishing(name: str, sent_key: str):
    """Orchestrates contact info verification, message generation, and dispatch."""
    # Check automated preference
    pref_key = f"birthday_auto_{name.lower()}"
    pref = database.get_memory(pref_key) # "approved", "denied", or ""
    
    if pref == "denied":
        logger.info(f"Automatic wishes for {name} are explicitly disabled by user.")
        return
        
    if not pref:
        # Prompt user once for permission
        # Pushes alert to UI and speaks
        msg = f"I noticed today is {name}'s birthday. Would you like me to send them birthday wishes?"
        voice.speak(msg)
        # Store temporary state so when user replies, Billae registers the approval
        database.store_memory(f"temp_birthday_wish_prompt", name, "temp")
        return
        
    if pref == "approved":
        # Proceed to send wish
        # 1. Determine platform and contact details
        platform = database.get_memory(f"preferred_platform_{name.lower()}", "whatsapp").lower()
        contact_detail = database.get_memory(f"contact_{name.lower()}")
        
        if not contact_detail:
            # Speak prompt to ask for contact details
            msg = f"It's {name}'s birthday today, but I don't have their contact details. What is their phone number or username?"
            voice.speak(msg)
            database.store_memory("temp_birthday_contact_prompt", name, "temp")
            return
            
        # 2. Generate personalized wish
        wish_msg = generate_birthday_message(name)
        
        # 3. Send message
        success = False
        if platform == "whatsapp":
            success = messaging.send_whatsapp_message(contact_detail, wish_msg)
        elif platform == "telegram":
            # For Telegram, we send using the bot to user chat
            # If contact_detail is chat_id
            success = messaging.send_telegram_message(wish_msg)
        elif platform == "sms":
            success = messaging.send_sms(wish_msg, contact_detail)
            
        if success:
            database.store_memory(sent_key, "true")
            voice.speak(f"Sent birthday wishes to {name} via {platform.title()}.")
        else:
            voice.speak(f"I tried to send birthday wishes to {name} via {platform.title()}, but it failed. Please check my connection.")

def generate_birthday_message(name: str) -> str:
    """Generates personalized birthday greetings using a default template or LLM."""
    # Check if we have customizable template in settings
    custom_template = database.get_setting("birthday_template")
    if custom_template:
        return custom_template.replace("{name}", name)
        
    # Standard greeting message
    import random
    messages = [
        f"Happy Birthday {name}! 🎂 Wishing you a fantastic day filled with joy and success. Have a blast!",
        f"Wishing you a very Happy Birthday, {name}! 🎉 Hope you have an incredible year ahead!",
        f"Happy Birthday, {name}! 🎈 May this year bring you closer to all your dreams and goals. Have a great day!"
    ]
    return random.choice(messages)
