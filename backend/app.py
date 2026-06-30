import os
import sys
import json
import logging
import datetime
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from typing import List, Dict, Any
from backend.config import Config
from backend import database

# Setup logging with a custom queue to stream logs to the UI via WebSockets
log_queue = []

class UIWebSocketHandler(logging.Handler):
    def emit(self, record):
        log_entry = self.format(record)
        log_queue.append(log_entry)
        if len(log_queue) > 100:
            log_queue.pop(0)

logger = logging.getLogger("billae")
logger.setLevel(logging.INFO)

# UI handler
ui_handler = UIWebSocketHandler()
ui_handler.setFormatter(logging.Formatter('%(asctime)s - %(levelname)s - %(message)s'))
logger.addHandler(ui_handler)

# Console handler so logs are visible in terminal
console_handler = logging.StreamHandler(sys.stdout)
console_handler.setFormatter(logging.Formatter('%(asctime)s - %(levelname)s - %(message)s'))
logger.addHandler(console_handler)

# Global main event loop reference for thread-safe websocket broadcasts
main_loop = None

# Create FastAPI app
app = FastAPI(title="Billae AI Assistant Backend")

@app.on_event("startup")
async def startup_event():
    global main_loop
    import asyncio
    main_loop = asyncio.get_running_loop()
    logger.info("Captured running event loop for thread-safe UI scheduling.")

def send_ui_event(event_type: str, data: Any):
    """Synchronously sends an event to the UI WebSockets from any thread."""
    global main_loop
    if main_loop and main_loop.is_running():
        import asyncio
        asyncio.run_coroutine_threadsafe(broadcast_ws(event_type, data), main_loop)
    else:
        logger.debug(f"Could not send UI event {event_type} - main loop not running.")

# Enable CORS for development
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Active WebSocket connections
active_connections: List[WebSocket] = []

async def broadcast_ws(event_type: str, data: Any):
    """Sends a JSON event to all connected WebSockets."""
    payload = {"type": event_type, "data": data}
    closed_connections = []
    for connection in active_connections:
        try:
            await connection.send_json(payload)
        except Exception:
            closed_connections.append(connection)
            
    for connection in closed_connections:
        if connection in active_connections:
            active_connections.remove(connection)

# ----------------- Models -----------------

class SettingUpdate(BaseModel):
    key: str
    value: str
    encrypt: bool = False

class ConnectionTestRequest(BaseModel):
    provider: str
    base_url: str = ""
    model: str = ""
    api_key: str = ""

class TaskCreate(BaseModel):
    title: str
    description: str = ""
    priority: str = "Medium"
    deadline: str = ""
    category: str = "General"

class TaskStatusUpdate(BaseModel):
    status: str

class ReminderCreate(BaseModel):
    message: str
    run_time: str
    interval: str = None

class MemoryCreate(BaseModel):
    key: str
    value: str
    memory_type: str = "fact"

class ChatMessage(BaseModel):
    message: str

# ----------------- Endpoints -----------------

@app.get("/api/status")
def get_status():
    import platform
    return {
        "status": "online",
        "system": platform.system(),
        "release": platform.release(),
        "time": datetime.datetime.now().isoformat()
    }

@app.get("/api/settings")
def get_settings():
    return database.get_all_settings()

@app.post("/api/settings")
def update_setting(setting: SettingUpdate):
    try:
        # Check if the key needs to be encrypted
        should_encrypt = setting.encrypt or setting.key.endswith('_key') or setting.key.endswith('_token') or 'auth' in setting.key
        database.set_setting(setting.key, setting.value, encrypt=should_encrypt)
        logger.info(f"Setting updated: {setting.key}")
        return {"status": "success"}
    except Exception as e:
        logger.error(f"Error updating setting {setting.key}: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/settings/test")
def test_settings_connection(test_req: ConnectionTestRequest):
    try:
        from backend.modules.llm import test_llm_connection
        res = test_llm_connection(
            test_req.provider,
            test_req.base_url,
            test_req.model,
            test_req.api_key
        )
        return res
    except Exception as e:
        logger.error(f"Error during connection test: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/tasks")
def get_tasks(status: str = None):
    return database.get_tasks(status)

@app.post("/api/tasks")
def create_task(task: TaskCreate):
    task_id = database.add_task(task.title, task.description, task.priority, task.deadline, task.category)
    logger.info(f"Task created: {task.title}")
    return {"status": "success", "id": task_id}

@app.put("/api/tasks/{task_id}")
def update_task(task_id: int, status_update: TaskStatusUpdate):
    database.update_task_status(task_id, status_update.status)
    logger.info(f"Task {task_id} status updated to {status_update.status}")
    return {"status": "success"}

@app.delete("/api/tasks/{task_id}")
def delete_task(task_id: int):
    database.delete_task(task_id)
    logger.info(f"Task {task_id} deleted")
    return {"status": "success"}

@app.get("/api/reminders")
def get_reminders():
    return database.get_active_reminders()

@app.post("/api/reminders")
def create_reminder(rem: ReminderCreate):
    rem_id = database.add_reminder(rem.message, rem.run_time, rem.interval)
    logger.info(f"Reminder scheduled: {rem.message} at {rem.run_time}")
    return {"status": "success", "id": rem_id}

@app.delete("/api/reminders/{rem_id}")
def cancel_reminder(rem_id: int):
    database.update_reminder_status(rem_id, "Cancelled")
    logger.info(f"Reminder {rem_id} cancelled")
    return {"status": "success"}

@app.get("/api/memory")
def get_memory():
    return database.get_all_memories()

@app.post("/api/memory")
def create_memory(mem: MemoryCreate):
    database.store_memory(mem.key, mem.value, mem.memory_type)
    logger.info(f"Stored memory: {mem.key} -> {mem.value}")
    return {"status": "success"}

@app.delete("/api/memory/{key}")
def delete_memory(key: str):
    database.delete_memory(key)
    logger.info(f"Deleted memory: {key}")
    return {"status": "success"}

@app.get("/api/chat/history")
def get_chat_history():
    return database.get_chat_history()

@app.delete("/api/chat/history")
def clear_chat():
    database.clear_chat_history()
    logger.info("Chat history cleared")
    return {"status": "success"}

# ----------------- WebSocket Routing -----------------

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    active_connections.append(websocket)
    logger.info("UI Client connected to WebSocket")
    
    # Send current backlog of logs
    for log in log_queue:
        await websocket.send_json({"type": "log", "data": log})
        
    try:
        while True:
            # Receive text messages or trigger signals
            data = await websocket.receive_text()
            payload = json.loads(data)
            
            event_type = payload.get("type")
            event_data = payload.get("data")
            
            if event_type == "ping":
                await websocket.send_json({"type": "pong", "data": "pong"})
            
            elif event_type == "text_query":
                # Process user text message via LLM routing
                logger.info(f"User (text): {event_data}")
                from backend.modules.llm import process_text_interaction
                # Run the interaction handler in the background or synchronously
                response = await process_text_interaction(event_data)
                # Response is sent back over websocket by the handler
                
    except WebSocketDisconnect:
        logger.info("UI Client disconnected from WebSocket")
        if websocket in active_connections:
            active_connections.remove(websocket)
    except Exception as e:
        logger.error(f"WebSocket error: {e}")
        if websocket in active_connections:
            active_connections.remove(websocket)

# ----------------- Frontend Mounting -----------------
# Static files mapping (frontend/ folder)
frontend_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "frontend")
if os.path.exists(frontend_path):
    app.mount("/", StaticFiles(directory=frontend_path, html=True), name="frontend")
else:
    logger.warning(f"Frontend static files directory not found at {frontend_path}")
