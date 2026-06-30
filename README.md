# Billae - Virtual Voice Assistant & Automation Hub

![Billae Banner](./docs/billae_banner.jpg)

Billae is a virtual voice assistant and scheduler designed to handle task automation, voice commands, calendars, messaging, and system control.

## Key Features

- **FastAPI Web Server**: High-performance backend hosting a rich web interface.
- **Background Wake-Word Listener**: Listens for the wake word continuously.
- **Task & Reminder Scheduler**: Manages tasks, alerts, and recurring events.
- **Speech Recognition & TTS**: Voice-based interactive controls.
- **Modular Architecture**:
  - `wakeword.py`: Audio listening and keyword detection.
  - `voice.py` / `llm.py`: Intent processing and responses.
  - `reminders.py` / `tasks.py` / `calendar.py`: Action executors.
  - `database.py`: Local database storage with secure credential key files.

## Technical Stack

- **Backend**: FastAPI, Uvicorn, Python 3
- **Frontend**: HTML5, Vanilla JavaScript, CSS3
- **Voice/Audio**: SpeechRecognition, pyttsx3
- **APIs & Automation**: Playwright, Google API Client, Requests
- **Security**: PyCryptodome

## Setup & Running

1. **Install Dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

2. **Run Billae**:
   Double-click `run_billae.bat` or run:
   ```bash
   python backend/main.py
   ```
   The application will initialize its SQLite database and start the web interface on `http://127.0.0.1:8000`.
