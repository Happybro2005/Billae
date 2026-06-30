import sqlite3
import os
import json
from datetime import datetime
from backend.config import Config, encrypt_val, decrypt_val

def get_db_connection():
    conn = sqlite3.connect(Config.DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    """Initializes database and creates all tables."""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # 1. Settings Table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS settings (
        key TEXT PRIMARY KEY,
        value TEXT,
        is_encrypted INTEGER DEFAULT 0
    )
    """)
    
    # 2. Tasks Table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS tasks (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        description TEXT,
        priority TEXT DEFAULT 'Medium',
        deadline TEXT,
        category TEXT DEFAULT 'General',
        status TEXT DEFAULT 'Pending'
    )
    """)
    
    # 3. Reminders Table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS reminders (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        message TEXT NOT NULL,
        run_time TEXT NOT NULL,
        interval TEXT, -- Null for one-shot, 'daily', 'weekly', or cron expression
        status TEXT DEFAULT 'Pending' -- 'Pending', 'Triggered', 'Cancelled'
    )
    """)
    
    # 4. Memory Table (relationships, habits, names)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS memory (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        entity_key TEXT UNIQUE,
        entity_value TEXT,
        entity_type TEXT DEFAULT 'fact', -- 'relationship', 'habit', 'fact', 'preference'
        updated_at TEXT
    )
    """)
    
    # 5. Chat History Table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS chat_history (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        role TEXT NOT NULL, -- 'user', 'assistant', 'system'
        content TEXT NOT NULL,
        timestamp TEXT NOT NULL
    )
    """)
    
    # Pre-populate default settings if they don't exist
    default_settings = [
        ('llm_provider', 'openai', 0),
        ('openai_api_base', 'https://api.openai.com/v1', 0),
        ('llm_model', 'gpt-4o-mini', 0),
        ('tts_provider', 'sapi5', 0),
        ('birthday_wishes_enabled', 'false', 0),
        ('whatsapp_enabled', 'false', 0),
        ('telegram_enabled', 'false', 0),
        ('sms_enabled', 'false', 0)
    ]
    
    for key, value, enc in default_settings:
        cursor.execute("INSERT OR IGNORE INTO settings (key, value, is_encrypted) VALUES (?, ?, ?)", (key, value, enc))
        
    conn.commit()
    conn.close()

# ----------------- Settings Helpers -----------------

def get_setting(key: str, default: str = "") -> str:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT value, is_encrypted FROM settings WHERE key = ?", (key,))
    row = cursor.fetchone()
    conn.close()
    if not row:
        return default
    
    value, is_encrypted = row['value'], row['is_encrypted']
    if is_encrypted:
        return decrypt_val(value)
    return value

def set_setting(key: str, value: str, encrypt: bool = False):
    conn = get_db_connection()
    cursor = conn.cursor()
    
    stored_val = encrypt_val(value) if encrypt else value
    enc_flag = 1 if encrypt else 0
    
    cursor.execute("""
    INSERT INTO settings (key, value, is_encrypted) 
    VALUES (?, ?, ?)
    ON CONFLICT(key) DO UPDATE SET value=excluded.value, is_encrypted=excluded.is_encrypted
    """, (key, stored_val, enc_flag))
    
    conn.commit()
    conn.close()

def get_all_settings():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT key, value, is_encrypted FROM settings")
    rows = cursor.fetchall()
    conn.close()
    
    settings = {}
    for row in rows:
        key = row['key']
        value = row['value']
        # Don't return actual encrypted passwords to frontend or decrypt them if they are requested for internal use.
        # But we return a masked value if it's encrypted so frontend knows it is set.
        if row['is_encrypted']:
            decrypted = decrypt_val(value)
            if decrypted:
                settings[key] = "********" if key.endswith('_key') or key.endswith('_token') or 'auth' in key else decrypted
            else:
                settings[key] = ""
        else:
            settings[key] = value
    return settings

# ----------------- Tasks Helpers -----------------

def add_task(title: str, description: str = "", priority: str = "Medium", deadline: str = "", category: str = "General") -> int:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
    INSERT INTO tasks (title, description, priority, deadline, category, status)
    VALUES (?, ?, ?, ?, ?, 'Pending')
    """, (title, description, priority, deadline, category))
    task_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return task_id

def get_tasks(status: str = None):
    conn = get_db_connection()
    cursor = conn.cursor()
    if status:
        cursor.execute("SELECT * FROM tasks WHERE status = ? ORDER BY deadline ASC, priority DESC", (status,))
    else:
        cursor.execute("SELECT * FROM tasks ORDER BY status DESC, deadline ASC, priority DESC")
    rows = cursor.fetchall()
    conn.close()
    return [dict(row) for row in rows]

def update_task_status(task_id: int, status: str):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE tasks SET status = ? WHERE id = ?", (status, task_id))
    conn.commit()
    conn.close()

def delete_task(task_id: int):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
    conn.commit()
    conn.close()

# ----------------- Reminders Helpers -----------------

def add_reminder(message: str, run_time: str, interval: str = None) -> int:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
    INSERT INTO reminders (message, run_time, interval, status)
    VALUES (?, ?, ?, 'Pending')
    """, (message, run_time, interval))
    rem_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return rem_id

def get_active_reminders():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM reminders WHERE status = 'Pending'")
    rows = cursor.fetchall()
    conn.close()
    return [dict(row) for row in rows]

def update_reminder_status(rem_id: int, status: str):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE reminders SET status = ? WHERE id = ?", (status, rem_id))
    conn.commit()
    conn.close()

def update_reminder_time(rem_id: int, new_time: str):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE reminders SET run_time = ?, status = 'Pending' WHERE id = ?", (new_time, rem_id))
    conn.commit()
    conn.close()

# ----------------- Memory Helpers -----------------

def store_memory(key: str, value: str, memory_type: str = 'fact'):
    conn = get_db_connection()
    cursor = conn.cursor()
    now_str = datetime.now().isoformat()
    cursor.execute("""
    INSERT INTO memory (entity_key, entity_value, entity_type, updated_at)
    VALUES (?, ?, ?, ?)
    ON CONFLICT(entity_key) DO UPDATE SET entity_value=excluded.entity_value, updated_at=excluded.updated_at
    """, (key.lower().strip(), value.strip(), memory_type, now_str))
    conn.commit()
    conn.close()

def get_memory(key: str, default: str = "") -> str:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT entity_value FROM memory WHERE entity_key = ?", (key.lower().strip(),))
    row = cursor.fetchone()
    conn.close()
    return row['entity_value'] if row else default

def get_all_memories():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT entity_key, entity_value, entity_type, updated_at FROM memory")
    rows = cursor.fetchall()
    conn.close()
    return [dict(row) for row in rows]

def delete_memory(key: str):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM memory WHERE entity_key = ?", (key.lower().strip(),))
    conn.commit()
    conn.close()

# ----------------- Chat History Helpers -----------------

def add_chat_msg(role: str, content: str):
    conn = get_db_connection()
    cursor = conn.cursor()
    now_str = datetime.now().isoformat()
    cursor.execute("""
    INSERT INTO chat_history (role, content, timestamp)
    VALUES (?, ?, ?)
    """, (role, content, now_str))
    conn.commit()
    conn.close()

def get_chat_history(limit: int = 15):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT role, content FROM chat_history ORDER BY id DESC LIMIT ?", (limit,))
    rows = cursor.fetchall()
    conn.close()
    return list(reversed([dict(row) for row in rows]))

def clear_chat_history():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM chat_history")
    conn.commit()
    conn.close()
