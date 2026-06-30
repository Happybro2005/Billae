import os
import subprocess
import shutil
from backend.app import logger

# Track launched processes to prevent Python garbage collection ResourceWarnings
_launched_processes = []

# Commonly used application paths or commands on Windows
APP_REGISTRY = {
    "chrome": ["chrome.exe", "chrome"],
    "google chrome": ["chrome.exe", "chrome"],
    "vs code": ["code.cmd", "code"],
    "vscode": ["code.cmd", "code"],
    "visual studio code": ["code.cmd", "code"],
    "notepad": ["notepad.exe"],
    "photoshop": ["photoshop.exe"],
    "calculator": ["calc.exe"],
    "explorer": ["explorer.exe"],
    "command prompt": ["cmd.exe"],
    "terminal": ["wt.exe", "cmd.exe"],
    "spotify": ["spotify.exe", os.path.expandvars(r"%APPDATA%\Spotify\Spotify.exe")]
}

def find_and_launch_app(app_name: str) -> bool:
    """Attempts to find and launch an application by name or executable."""
    app_key = app_name.lower().strip()
    
    # Check registry lookup
    cmds = APP_REGISTRY.get(app_key, [f"{app_key}.exe", app_key])
    
    for cmd in cmds:
        # Check if the command exists in PATH
        if shutil.which(cmd.split()[0]):
            try:
                proc = subprocess.Popen(cmd, shell=True)
                _launched_processes.append(proc)
                logger.info(f"Successfully launched app: {app_name} using command: {cmd}")
                return True
            except Exception as e:
                logger.error(f"Error launching {cmd} via PATH: {e}")
                
        # Check if absolute path or direct executable runs
        if os.path.exists(cmd):
            try:
                os.startfile(cmd)
                logger.info(f"Successfully launched app: {app_name} using path: {cmd}")
                return True
            except Exception as e:
                logger.error(f"Error launching {cmd} via startfile: {e}")
                
    # Fallback: Try launching via Windows 'start' shell command directly
    try:
        # Try to run it as a generic shell start command
        proc = subprocess.Popen(f"start {app_key}", shell=True)
        _launched_processes.append(proc)
        logger.info(f"Attempted fallback launch for: {app_name} via shell start")
        return True
    except Exception as e:
        logger.error(f"Fallback shell start failed for {app_name}: {e}")
        
    return False

def execute_launch_command(command: str) -> str:
    """Parses launch commands and executes the app opening."""
    # E.g. "open chrome", "launch vs code", "start calculator"
    cmd = command.lower().strip()
    for verb in ["open ", "launch ", "start "]:
        if cmd.startswith(verb):
            app_name = command[len(verb):].strip()
            if find_and_launch_app(app_name):
                return f"Opening {app_name}..."
            else:
                return f"I tried to open {app_name}, but couldn't locate it on your system."
                
    return "Could not understand which application to open."
