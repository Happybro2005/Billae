import time
import os
import sys
import threading
from backend.app import logger, broadcast_ws
from backend import database
from backend.modules import voice

# Try importing winsound (Windows specific)
try:
    import winsound
    WINSOUND_AVAILABLE = True
except ImportError:
    WINSOUND_AVAILABLE = False

is_active_listening = False
is_listening_initialized = False

def play_activation_sound():
    """Plays an activation sound using Windows winsound or via frontend broadcast."""
    # Try local beep or wave file
    if WINSOUND_AVAILABLE:
        try:
            # High-pitched activation chime
            winsound.Beep(2000, 100)
            winsound.Beep(2500, 150)
            return
        except Exception:
            pass
            
    # Fallback/Addition: Ask frontend to play activation chime
    import asyncio
    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            asyncio.run_coroutine_threadsafe(broadcast_ws("play_sound", "activate"), loop)
    except Exception:
        pass

def wake_up():
    """Triggers assistant activation, audio feedback, and prompts the user."""
    global is_active_listening
    if is_active_listening:
        return
        
    is_active_listening = True
    logger.info("Billae woke up! Activating voice conversation loop...")
    
    # 1. Play chime
    play_activation_sound()
    
    # 2. Inform Web UI
    import asyncio
    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            asyncio.run_coroutine_threadsafe(broadcast_ws("state_change", "listening"), loop)
            asyncio.run_coroutine_threadsafe(broadcast_ws("assistant_status", "listening"), loop)
    except Exception:
        pass
        
    # 3. Say greeting
    import random
    greetings = ["Yes?", "I'm listening.", "How can I help you?", "Yes, boss?"]
    greeting = random.choice(greetings)
    voice.speak(greeting)
    
    # 4. Spin off the active listening session in a separate thread so it doesn't block
    threading.Thread(target=active_listening_loop, daemon=True).start()

def active_listening_loop():
    """Listens for the user's command, runs it through the LLM, and responds. Keeps listening if context continues."""
    global is_active_listening
    consecutive_empty = 0
    
    # Wait for greeting to finish speaking before listening
    time.sleep(1.5)
    
    while is_active_listening:
        # Check if microphone is available
        if not voice.STT_AVAILABLE:
            logger.warning("Microphone STT library not available. Exiting voice loop.")
            break
            
        # Listen for command
        logger.info("Listening for command...")
        user_input = voice.listen_local(timeout=6, phrase_time_limit=12)
        
        if not user_input.strip():
            consecutive_empty += 1
            if consecutive_empty >= 2:
                # Go back to sleep
                logger.info("No speech detected. Putting Billae back to sleep.")
                break
            time.sleep(0.5)
            continue
            
        consecutive_empty = 0
        
        # Broadcast user speech to UI
        import asyncio
        try:
            loop = asyncio.get_event_loop()
            if loop.is_running():
                asyncio.run_coroutine_threadsafe(broadcast_ws("user_message", user_input), loop)
        except Exception:
            pass
            
        # Process the command via LLM
        from backend.modules.llm import process_voice_interaction
        should_continue = process_voice_interaction(user_input)
        
        if not should_continue:
            logger.info("Conversation ended by request or command.")
            break
            
        # Wait a short moment before next listening cycle
        time.sleep(1.0)
        
    is_active_listening = False
    logger.info("Billae is now sleeping (low-power wake word mode active).")
    
    # Inform Web UI
    import asyncio
    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            asyncio.run_coroutine_threadsafe(broadcast_ws("state_change", "idle"), loop)
            asyncio.run_coroutine_threadsafe(broadcast_ws("assistant_status", "sleeping"), loop)
    except Exception:
        pass

def start_listening(stop_checker):
    """Starts the background wake-word listener thread."""
    global is_listening_initialized
    if is_listening_initialized:
        return
        
    if not voice.STT_AVAILABLE:
        logger.warning("STT libraries missing. Wake-word background listening is disabled. Running in Web Interface mode.")
        return
        
    is_listening_initialized = True
    
    import speech_recognition as sr
    r = sr.Recognizer()
    
    try:
        m = sr.Microphone()
        logger.info("Calibrating wake-word microphone (ambient noise adjustments)...")
        with m as source:
            r.adjust_for_ambient_noise(source, duration=1.0)
        logger.info("Wake-word microphone calibrated. Active wake-words: 'Hello Billae', 'Hey Billae'")
    except Exception as e:
        logger.error(f"Failed to initialize microphone for wake-word: {e}. Voice activation disabled.")
        return

    def wake_word_callback(recognizer, audio):
        global is_active_listening
        # Ignore wake words if we are already in an active conversational session
        if is_active_listening:
            return
            
        try:
            # Perform fast, free local Google Speech transcription
            text = recognizer.recognize_google(audio).lower()
            logger.info(f"WakeWord Background Listener heard: '{text}'")
            
            if "hello billae" in text or "hey billae" in text or "hello billy" in text or "hey billy" in text or "billae" in text:
                wake_up()
        except sr.UnknownValueError:
            # Expected, ignores background chatter
            pass
        except Exception as e:
            logger.debug(f"Wake-word transcription error: {e}")

    # Start listening in background
    # phrase_threshold: seconds of non-speaking audio before phrase is considered complete
    r.phrase_threshold = 0.5
    r.non_speaking_duration = 0.4
    
    # Starts thread
    stop_listening_fn = r.listen_in_background(m, wake_word_callback, phrase_time_limit=4)
    
    # Maintain thread and check for stop signal
    while not stop_checker():
        time.sleep(0.5)
        
    # Call stopper function
    stop_listening_fn(wait_for_stop=False)
    logger.info("Background wake-word listener stopped.")
