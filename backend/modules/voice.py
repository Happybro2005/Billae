import os
import time
import requests
import threading
from backend.app import logger, broadcast_ws
from backend import database

# Flag to check if libraries are available
TTS_AVAILABLE = False
STT_AVAILABLE = False

try:
    import pyttsx3
    TTS_AVAILABLE = True
except ImportError:
    logger.warning("pyttsx3 not installed. TTS will default to Web Browser Synthesis.")

try:
    import speech_recognition as sr
    STT_AVAILABLE = True
except ImportError:
    logger.warning("speech_recognition not installed. STT will default to Web Browser Microphone.")

# Global lock for TTS to prevent overlapping audio
tts_lock = threading.Lock()

def speak(text: str):
    """Speaks the text using the selected TTS provider (Offline SAPI5, ElevenLabs, or Web fallback)."""
    logger.info(f"Billae says: '{text}'")
    
    # Broadcast to UI chat log
    import asyncio
    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            asyncio.run_coroutine_threadsafe(broadcast_ws("assistant_response", text), loop)
    except Exception:
        pass

    provider = database.get_setting("tts_provider", "sapi5")
    
    # Fallback to Web TTS if local is unavailable or selected
    if provider == "web" or not TTS_AVAILABLE:
        speak_web_fallback(text)
        return

    if provider == "elevenlabs":
        api_key = database.get_setting("elevenlabs_api_key")
        if not api_key:
            logger.warning("ElevenLabs API key not configured. Falling back to SAPI5 offline voice.")
            provider = "sapi5"
        else:
            # Try ElevenLabs, if fails fallback to SAPI5
            if speak_elevenlabs(text, api_key):
                return
            provider = "sapi5"

    if provider == "sapi5" and TTS_AVAILABLE:
        speak_sapi5(text)
    else:
        # Ultimate fallback
        speak_web_fallback(text)

def speak_sapi5(text: str):
    """Speaks text locally using pyttsx3 (SAPI5 on Windows)."""
    def run_speech():
        with tts_lock:
            try:
                # Need to initialize inside the thread or use standard lock
                engine = pyttsx3.init()
                voices = engine.getProperty('voices')
                voice_id = database.get_setting("sapi5_voice_id")
                if voice_id:
                    engine.setProperty('voice', voice_id)
                else:
                    # Choose a female voice by default if available, or just the first one
                    for voice in voices:
                        if "female" in voice.name.lower() or "zira" in voice.name.lower():
                            engine.setProperty('voice', voice.id)
                            break
                            
                engine.setProperty('rate', 175) # Conversational speed
                
                # Signal frontend that Billae starts speaking
                trigger_frontend_speak_state(True)
                engine.say(text)
                engine.runAndWait()
                trigger_frontend_speak_state(False)
            except Exception as e:
                logger.error(f"SAPI5 speech failed: {e}")
                speak_web_fallback(text)
                
    # Run in a separate thread so it doesn't block the FastAPI request
    threading.Thread(target=run_speech, daemon=True).start()

def speak_elevenlabs(text: str, api_key: str) -> bool:
    """Speaks text using ElevenLabs API (returns True on success)."""
    try:
        voice_id = database.get_setting("elevenlabs_voice_id", "21m00Tcm4TlvDq8ikWAM") # Rachel (default)
        url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}/stream"
        
        headers = {
            "Accept": "audio/mpeg",
            "Content-Type": "application/json",
            "xi-api-key": api_key
        }
        
        data = {
            "text": text,
            "model_id": "eleven_monolingual_v1",
            "voice_settings": {
                "stability": 0.5,
                "similarity_boost": 0.75
            }
        }
        
        response = requests.post(url, json=data, headers=headers, stream=True, timeout=15)
        if response.status_code != 200:
            logger.error(f"ElevenLabs API failed with status code {response.status_code}")
            return False
            
        # Play the MP3 stream. Since we are on Windows, we can save it and play it.
        # To avoid extra dependencies, let's write to a temp file and play it or stream to UI.
        # Actually, streaming audio directly to the frontend web page via WebSockets is the most 
        # elegant solution for a premium dashboard. We will send the text to UI and let UI speak it, 
        # or play it via browser. For now, let's do browser TTS fallback or write file.
        # Let's save to a temp wav file and use winsound if we can decode, but winsound doesn't play MP3.
        # So we fall back to web-based TTS or browser audio playback.
        # Let's send the audio data directly to the web client to play!
        import base64
        audio_content = response.content
        audio_base64 = base64.b64encode(audio_content).decode('utf-8')
        
        import asyncio
        loop = asyncio.get_event_loop()
        if loop.is_running():
            asyncio.run_coroutine_threadsafe(
                broadcast_ws("play_audio", {"audio": audio_base64, "type": "audio/mpeg"}), 
                loop
            )
        return True
    except Exception as e:
        logger.error(f"ElevenLabs speech failed: {e}")
        return False

def speak_web_fallback(text: str):
    """Fallback: Tells the web client to speak using the browser's SpeechSynthesis API."""
    import asyncio
    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            asyncio.run_coroutine_threadsafe(broadcast_ws("speak_web", text), loop)
    except Exception as e:
        logger.error(f"Failed to trigger web TTS fallback: {e}")

def trigger_frontend_speak_state(is_speaking: bool):
    """Informs the frontend web page when Billae starts/stops talking to animate UI."""
    import asyncio
    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            state = "speaking" if is_speaking else "idle"
            asyncio.run_coroutine_threadsafe(broadcast_ws("state_change", state), loop)
    except Exception:
        pass

# ----------------- Speech to Text (STT) -----------------

def listen_local(timeout: int = 5, phrase_time_limit: int = 10) -> str:
    """Listens to the default local microphone and transcribes using Google STT or Whisper API."""
    if not STT_AVAILABLE:
        logger.warning("Speech recognition library not available locally.")
        return ""
        
    r = sr.Recognizer()
    try:
        with sr.Microphone() as source:
            logger.info("Listening locally...")
            # Adjust ambient noise
            r.adjust_for_ambient_noise(source, duration=0.6)
            
            # Send status update to UI
            import asyncio
            loop = asyncio.get_event_loop()
            if loop.is_running():
                asyncio.run_coroutine_threadsafe(broadcast_ws("state_change", "listening"), loop)
                
            audio = r.listen(source, timeout=timeout, phrase_time_limit=phrase_time_limit)
            
            # Reset UI status
            if loop.is_running():
                asyncio.run_coroutine_threadsafe(broadcast_ws("state_change", "processing"), loop)
            
            logger.info("Transcribing audio...")
            
            provider = database.get_setting("stt_provider", "google")
            
            if provider == "whisper":
                api_key = database.get_setting("openai_api_key")
                if api_key:
                    # transcribe using OpenAI Whisper API
                    try:
                        text = r.recognize_whisper_api(audio, api_key=api_key)
                        logger.info(f"Transcription (Whisper): {text}")
                        return text
                    except Exception as e:
                        logger.error(f"Whisper STT failed: {e}. Falling back to Google.")
                
            # Default fallback: free Google Web Speech Recognition
            text = r.recognize_google(audio)
            logger.info(f"Transcription (Google): {text}")
            return text
            
    except sr.WaitTimeoutError:
        logger.info("Listening timed out (no speech detected).")
        return ""
    except Exception as e:
        logger.error(f"Error during microphone recording/transcription: {e}")
        return ""
