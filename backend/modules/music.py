import ctypes
import time
from backend.app import logger

# Virtual Key Codes on Windows
VK_VOLUME_MUTE = 0xAD       # 173
VK_VOLUME_DOWN = 0xAE       # 174
VK_VOLUME_UP = 0xAF         # 175
VK_MEDIA_NEXT_TRACK = 0xB0  # 176
VK_MEDIA_PREV_TRACK = 0xB1  # 177
VK_MEDIA_STOP = 0xB2        # 178
VK_MEDIA_PLAY_PAUSE = 0xB3   # 179

def send_key_event(vk_code: int):
    """Sends a key down followed by key up event for the specified Virtual Key code."""
    try:
        # Key down
        ctypes.windll.user32.keybd_event(vk_code, 0, 0, 0)
        time.sleep(0.05)
        # Key up (2 is the flag for KEYEVENTF_KEYUP)
        ctypes.windll.user32.keybd_event(vk_code, 0, 2, 0)
        return True
    except Exception as e:
        logger.error(f"Failed to send keyboard event for key {vk_code}: {e}")
        return False

def play_pause():
    logger.info("Executing Media Command: Play/Pause")
    return send_key_event(VK_MEDIA_PLAY_PAUSE)

def stop():
    logger.info("Executing Media Command: Stop")
    return send_key_event(VK_MEDIA_STOP)

def next_track():
    logger.info("Executing Media Command: Next Track")
    return send_key_event(VK_MEDIA_NEXT_TRACK)

def prev_track():
    logger.info("Executing Media Command: Previous Track")
    return send_key_event(VK_MEDIA_PREV_TRACK)

def volume_up(times: int = 3):
    logger.info(f"Executing Media Command: Volume Up x{times}")
    success = True
    for _ in range(times):
        success = success and send_key_event(VK_VOLUME_UP)
        time.sleep(0.02)
    return success

def volume_down(times: int = 3):
    logger.info(f"Executing Media Command: Volume Down x{times}")
    success = True
    for _ in range(times):
        success = success and send_key_event(VK_VOLUME_DOWN)
        time.sleep(0.02)
    return success

def volume_mute():
    logger.info("Executing Media Command: Mute/Unmute")
    return send_key_event(VK_VOLUME_MUTE)

def execute_music_command(command: str) -> str:
    """Dispatches textual commands to music control methods."""
    cmd = command.lower().strip()
    if any(x in cmd for x in ["play", "pause", "resume"]):
        play_pause()
        return "Toggled playback."
    elif "stop" in cmd:
        stop()
        return "Stopped playback."
    elif any(x in cmd for x in ["next", "skip"]):
        next_track()
        return "Skipped to the next track."
    elif any(x in cmd for x in ["previous", "back"]):
        prev_track()
        return "Went to the previous track."
    elif "mute" in cmd:
        volume_mute()
        return "Toggled system volume mute status."
    elif "up" in cmd or "louder" in cmd:
        volume_up()
        return "Increased system volume."
    elif "down" in cmd or "quieter" in cmd or "lower" in cmd:
        volume_down()
        return "Decreased system volume."
    else:
        return "Unknown music control command."
