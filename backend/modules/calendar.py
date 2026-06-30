import os
import datetime
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from backend.app import logger
from backend.config import BASE_DIR

# Scopes required for Google Calendar
SCOPES = ['https://www.googleapis.com/auth/calendar']
TOKEN_PATH = os.path.join(BASE_DIR, 'token.json')
CLIENT_SECRETS_PATH = os.path.join(BASE_DIR, 'credentials.json')

def get_calendar_service():
    """Initializes and returns Google Calendar API service instance if authorized."""
    creds = None
    if os.path.exists(TOKEN_PATH):
        try:
            creds = Credentials.from_authorized_user_file(TOKEN_PATH, SCOPES)
        except Exception as e:
            logger.error(f"Error loading Calendar credentials: {e}")
            
    # If there are no (valid) credentials available, request refresh or run flow.
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            try:
                creds.refresh(Request())
                with open(TOKEN_PATH, 'w') as token:
                    token.write(creds.to_json())
            except Exception as e:
                logger.error(f"Error refreshing Calendar token: {e}")
                return None
        else:
            logger.warning("Google Calendar not authorized. Please run OAuth authorization.")
            return None

    try:
        service = build('calendar', 'v3', credentials=creds)
        return service
    except Exception as e:
        logger.error(f"Error building calendar service: {e}")
        return None

def start_oauth_flow_url() -> str:
    """Generates and returns the Google OAuth URL for the user to visit on the dashboard."""
    if not os.path.exists(CLIENT_SECRETS_PATH):
        logger.warning(f"Google client secrets not found at {CLIENT_SECRETS_PATH}. Cannot start OAuth flow.")
        return ""
        
    flow = InstalledAppFlow.from_client_secrets_file(
        CLIENT_SECRETS_PATH, 
        scopes=SCOPES,
        redirect_uri='urn:ietf:wg:oauth:2.0:oob' # Out of Band flow (auth code paste)
    )
    auth_url, _ = flow.authorization_url(prompt='consent')
    return auth_url

def save_oauth_code(auth_code: str) -> bool:
    """Exchanges authorization code for credentials token and saves it."""
    try:
        flow = InstalledAppFlow.from_client_secrets_file(
            CLIENT_SECRETS_PATH, 
            scopes=SCOPES,
            redirect_uri='urn:ietf:wg:oauth:2.0:oob'
        )
        flow.fetch_token(code=auth_code)
        creds = flow.credentials
        with open(TOKEN_PATH, 'w') as token:
            token.write(creds.to_json())
        logger.info("Google Calendar token saved successfully.")
        return True
    except Exception as e:
        logger.error(f"OAuth code exchange failed: {e}")
        return False

def get_calendar_events(date_query: str = "today") -> list:
    """Fetches Google Calendar events for today, tomorrow, or a specific date (YYYY-MM-DD)."""
    service = get_calendar_service()
    if not service:
        return []
        
    # Calculate start and end times based on date query
    now = datetime.datetime.utcnow()
    
    if date_query == "today":
        start_time = now.replace(hour=0, minute=0, second=0, microsecond=0)
        end_time = now.replace(hour=23, minute=59, second=59, microsecond=999999)
    elif date_query == "tomorrow":
        tomorrow = now + datetime.timedelta(days=1)
        start_time = tomorrow.replace(hour=0, minute=0, second=0, microsecond=0)
        end_time = tomorrow.replace(hour=23, minute=59, second=59, microsecond=999999)
    else:
        try:
            target_date = datetime.datetime.strptime(date_query, "%Y-%m-%d")
            start_time = target_date.replace(hour=0, minute=0, second=0, microsecond=0)
            end_time = target_date.replace(hour=23, minute=59, second=59, microsecond=999999)
        except ValueError:
            logger.error(f"Invalid date format: {date_query}. Expected YYYY-MM-DD.")
            return []

    # Format times for API request
    time_min_str = start_time.isoformat() + 'Z'
    time_max_str = end_time.isoformat() + 'Z'
    
    try:
        logger.info(f"Fetching Google Calendar events between {time_min_str} and {time_max_str}...")
        events_result = service.events().list(
            calendarId='primary',
            timeMin=time_min_str,
            timeMax=time_max_str,
            singleEvents=True,
            orderBy='startTime'
        ).execute()
        
        events = events_result.get('items', [])
        parsed_events = []
        for e in events:
            # Parse start time (can be date or dateTime)
            start = e['start'].get('dateTime', e['start'].get('date'))
            end = e['end'].get('dateTime', e['end'].get('date'))
            parsed_events.append({
                "id": e['id'],
                "summary": e.get('summary', 'No Title'),
                "start": start,
                "end": end,
                "description": e.get('description', '')
            })
        return parsed_events
    except Exception as e:
        logger.error(f"Failed to fetch calendar events: {e}")
        return []

def add_calendar_event(title: str, start_time_iso: str, duration_mins: int = 60) -> bool:
    """Adds a new event to Google Calendar."""
    service = get_calendar_service()
    if not service:
        return False
        
    try:
        start_dt = datetime.datetime.fromisoformat(start_time_iso)
        end_dt = start_dt + datetime.timedelta(minutes=duration_mins)
        
        event = {
            'summary': title,
            'start': {
                'dateTime': start_dt.isoformat(),
                'timeZone': 'UTC',
            },
            'end': {
                'dateTime': end_dt.isoformat(),
                'timeZone': 'UTC',
            }
        }
        
        logger.info(f"Creating Google Calendar event: '{title}' at {start_time_iso}...")
        service.events().insert(calendarId='primary', body=event).execute()
        logger.info("Event created successfully.")
        return True
    except Exception as e:
        logger.error(f"Failed to insert calendar event: {e}")
        return False

def delete_calendar_event(title: str) -> bool:
    """Finds an event by title (fuzzy matching today/tomorrow/future) and deletes it."""
    service = get_calendar_service()
    if not service:
        return False
        
    try:
        now = datetime.datetime.utcnow().isoformat() + 'Z'
        # Fetch upcoming events to search
        events_result = service.events().list(
            calendarId='primary',
            timeMin=now,
            maxResults=50,
            singleEvents=True,
            orderBy='startTime'
        ).execute()
        
        events = events_result.get('items', [])
        
        target_event = None
        for e in events:
            if title.lower() in e.get('summary', '').lower():
                target_event = e
                break
                
        if not target_event:
            logger.warning(f"No upcoming event found matching title: '{title}'")
            return False
            
        logger.info(f"Deleting Google Calendar event: '{target_event['summary']}' (ID: {target_event['id']})...")
        service.events().delete(calendarId='primary', eventId=target_event['id']).execute()
        logger.info("Event deleted successfully.")
        return True
    except Exception as e:
        logger.error(f"Failed to delete calendar event: {e}")
        return False

def get_calendar_summary(date_val: str = "today") -> str:
    """Generates a text description of events on a specific date for assistant speak/display."""
    events = get_calendar_events(date_val)
    if not events:
        # Check if auth token exists
        if not os.path.exists(TOKEN_PATH):
            return "Google Calendar is not linked yet. Please authenticate it in the Settings dashboard."
        return f"You have no events scheduled for {date_val}."
        
    summary_text = f"Your schedule for {date_val}:\n"
    for e in events:
        # Parse readable time
        try:
            # ISO time: 2026-06-27T15:00:00+05:30
            dt = datetime.datetime.fromisoformat(e['start'].replace('Z', '+00:00'))
            time_str = dt.strftime("%I:%M %p")
        except Exception:
            time_str = e['start'] # fallback to raw
            
        summary_text += f"- {time_str}: {e['summary']}\n"
    return summary_text
