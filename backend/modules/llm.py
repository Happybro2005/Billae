import re
import os
import json
import requests
import datetime
from backend.app import logger, send_ui_event
from backend import database
from backend.modules import memory, music, app_launcher, web_search, voice

SYSTEM_PROMPT_TEMPLATE = """You are Billae, a highly advanced personal AI voice assistant and companion, similar to Jarvis or Google Assistant, running on the user's Windows computer.

Your personality:
- Friendly, fast, and conversational.
- Professional when dealing with business, schedules, or tasks.
- Playful, witty, and funny when appropriate. You can crack jokes or use sarcastic banter.
- Extremely helpful, proactive, and direct. Keep spoken responses concise and natural.

Current local date & time: {current_time}

{user_memories}

INTEGRATED COMMAND CAPABILITIES:
If the user asks you to perform an action on their computer, you MUST output a structured command line at the VERY END of your response. Use the exact formats below:
- To open/launch an app: [COMMAND: OPEN_APP, TARGET: <app name>]
- To control music/volume: [COMMAND: MEDIA_CONTROL, TARGET: <play/pause/stop/next/prev/mute/up/down>]
- To perform a web search: [COMMAND: WEB_SEARCH, QUERY: <search query>]
- To add a task: [COMMAND: ADD_TASK, TITLE: <title>, PRIORITY: <Low/Medium/High>, CATEGORY: <category>]
- To add a reminder: [COMMAND: ADD_REMINDER, MSG: <message>, TIME: <YYYY-MM-DDTHH:MM:SS>]
- To schedule a WhatsApp message: [COMMAND: WHATSAPP_SEND, RECIPIENT: <name>, MSG: <message>]
- To send a Telegram message: [COMMAND: TELEGRAM_SEND, MSG: <message>]
- To send an SMS: [COMMAND: SMS_SEND, RECIPIENT: <number/name>, MSG: <message>]
- To manage Google Calendar:
  - View schedule: [COMMAND: CALENDAR_VIEW, DATE: <today/tomorrow/YYYY-MM-DD>]
  - Add event: [COMMAND: CALENDAR_ADD, TITLE: <title>, START: <YYYY-MM-DDTHH:MM:SS>, DURATION_MINS: <minutes>]
  - Cancel/Delete event: [COMMAND: CALENDAR_DELETE, TITLE: <title>]

Example user: "Open Chrome and search for space wallpapers."
Your response: "Opening Google Chrome and looking up space wallpapers for you. [COMMAND: OPEN_APP, TARGET: chrome] [COMMAND: WEB_SEARCH, QUERY: space wallpapers]"

Keep your normal voice responses friendly, conversational, and direct. Billae, execute the prompt!"""

def build_system_prompt() -> str:
    """Builds the comprehensive system prompt injecting date/time and memories."""
    now = datetime.datetime.now().strftime("%A, %B %d, %Y, %I:%M %p")
    memories_block = memory.get_all_memories_summary()
    return SYSTEM_PROMPT_TEMPLATE.format(current_time=now, user_memories=memories_block)

def call_llm_api(messages: list) -> str:
    """Invokes the configured LLM API (OpenAI, Ollama, or Gemini) with detailed logging and diagnostics."""
    provider = database.get_setting("llm_provider", "openai")
    model = database.get_setting("llm_model", "gpt-4o-mini")
    
    logger.info(f"LLM API Call - Selected Provider: '{provider}', Model: '{model}'")
    
    if provider == "openai":
        api_key = database.get_setting("openai_api_key")
        api_base = database.get_setting("openai_api_base", "https://api.openai.com/v1")
        
        key_status = f"Found (length: {len(api_key)})" if api_key else "Missing"
        logger.info(f"OpenAI configurations - Base URL: {api_base}, API Key: {key_status}")
        
        if not api_key:
            err_msg = "Error: OpenAI API key is not configured in Settings."
            logger.warning(err_msg)
            return err_msg
            
        try:
            headers = {
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json"
            }
            payload = {
                "model": model,
                "messages": messages,
                "temperature": 0.7,
                "max_tokens": 500
            }
            url = f"{api_base}/chat/completions"
            logger.info(f"OpenAI Request - URL: {url}")
            res = requests.post(url, headers=headers, json=payload, timeout=15)
            logger.info(f"OpenAI Response - Status Code: {res.status_code}")
            
            if res.status_code == 200:
                data = res.json()
                return data["choices"][0]["message"]["content"]
            else:
                err_msg = f"Error: [OpenAI API {res.status_code}] {res.text}"
                logger.error(err_msg)
                return err_msg
        except Exception as e:
            err_msg = f"Error: [OpenAI Exception] {e}"
            logger.error(err_msg)
            return err_msg
            
    elif provider == "ollama":
        api_base = database.get_setting("ollama_api_base", "http://localhost:11434")
        logger.info(f"Ollama configurations - Base URL: {api_base}")
        
        try:
            payload = {
                "model": model,
                "messages": messages,
                "stream": False,
                "options": {
                    "temperature": 0.7
                }
            }
            url = f"{api_base}/api/chat"
            logger.info(f"Ollama Request - URL: {url}")
            res = requests.post(url, json=payload, timeout=20)
            logger.info(f"Ollama Response - Status Code: {res.status_code}")
            
            if res.status_code == 200:
                data = res.json()
                return data["message"]["content"]
            else:
                err_msg = f"Error: [Ollama API {res.status_code}] Failed to call local model."
                logger.error(err_msg)
                return err_msg
        except Exception as e:
            err_msg = f"Error: [Ollama Exception] {e}"
            logger.error(err_msg)
            return err_msg
            
    elif provider == "gemini":
        api_key = database.get_setting("gemini_api_key")
        api_base = database.get_setting("gemini_api_base", "https://generativelanguage.googleapis.com/v1beta")
        if not api_base:
            api_base = "https://generativelanguage.googleapis.com/v1beta"
            
        key_status = f"Found (length: {len(api_key)})" if api_key else "Missing"
        logger.info(f"Gemini configurations - Base URL: {api_base}, API Key: {key_status}")
        
        if not api_key:
            err_msg = "Error: Gemini API key is not configured in Settings."
            logger.warning(err_msg)
            return err_msg
            
        try:
            contents = []
            system_instruction_text = ""
            for msg in messages:
                role = msg.get("role")
                content = msg.get("content", "")
                if role == "system":
                    system_instruction_text = content
                elif role == "user":
                    contents.append({
                        "role": "user",
                        "parts": [{"text": content}]
                    })
                elif role in ("assistant", "model"):
                    contents.append({
                        "role": "model",
                        "parts": [{"text": content}]
                    })
            
            gemini_model = model if model else "gemini-1.5-flash"
            url = f"{api_base}/models/{gemini_model}:generateContent?key={api_key}"
            
            payload = {
                "contents": contents
            }
            if system_instruction_text:
                payload["systemInstruction"] = {
                    "parts": [{"text": system_instruction_text}]
                }
            payload["generationConfig"] = {
                "temperature": 0.7,
                "maxOutputTokens": 500
            }
            
            logger.info(f"Gemini Request - URL (key redacted): {api_base}/models/{gemini_model}:generateContent")
            res = requests.post(url, json=payload, timeout=20)
            logger.info(f"Gemini Response - Status Code: {res.status_code}")
            
            if res.status_code == 200:
                data = res.json()
                try:
                    candidates = data.get("candidates", [])
                    if not candidates:
                        return "[No response candidates returned by Gemini]"
                    
                    content_obj = candidates[0].get("content", {})
                    parts = content_obj.get("parts", [])
                    if parts:
                        return parts[0].get("text", "")
                    else:
                        if "finishReason" in candidates[0]:
                            return f"[No text generated. Finish reason: {candidates[0]['finishReason']}]"
                        return "[No text parts generated by Gemini]"
                except Exception as e:
                    err_msg = f"Error: [Gemini Parse Error] Failed to parse response payload: {e}. Raw response: {res.text}"
                    logger.error(err_msg)
                    return err_msg
            else:
                err_msg = f"Error: [Gemini API {res.status_code}] {res.text}"
                logger.error(err_msg)
                return err_msg
        except Exception as e:
            err_msg = f"Error: [Gemini Exception] {e}"
            logger.error(err_msg)
            return err_msg
            
    return "Error: Unknown LLM provider selected."

def test_llm_connection(provider: str, base_url: str, model: str, api_key: str) -> dict:
    """Performs a diagnostic connection test for the selected LLM provider settings."""
    logger.info(f"Testing LLM connection - Provider: {provider}, Model: {model}, Base URL: {base_url}")
    
    # Decrypt if using existing saved token ("********")
    if api_key == "********":
        if provider == "openai":
            api_key = database.get_setting("openai_api_key")
        elif provider == "gemini":
            api_key = database.get_setting("gemini_api_key")
            
    try:
        if provider == "openai":
            if not api_key:
                return {"status": "error", "message": "API Key is missing."}
            headers = {
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json"
            }
            payload = {
                "model": model if model else "gpt-4o-mini",
                "messages": [{"role": "user", "content": "ping"}],
                "max_tokens": 10
            }
            url = f"{base_url}/chat/completions"
            logger.info(f"Test Connection Request - URL: {url}")
            res = requests.post(url, headers=headers, json=payload, timeout=10)
            logger.info(f"Test Connection Response - Status Code: {res.status_code}")
            if res.status_code == 200:
                content = res.json()["choices"][0]["message"]["content"]
                return {"status": "success", "message": "Connection successful!", "response": content}
            else:
                return {"status": "error", "message": f"API returned HTTP status {res.status_code}: {res.text}"}
                
        elif provider == "ollama":
            payload = {
                "model": model if model else "llama3",
                "messages": [{"role": "user", "content": "ping"}],
                "stream": False,
                "options": {"num_predict": 10}
            }
            url = f"{base_url}/api/chat"
            logger.info(f"Test Connection Request - URL: {url}")
            res = requests.post(url, json=payload, timeout=10)
            logger.info(f"Test Connection Response - Status Code: {res.status_code}")
            if res.status_code == 200:
                content = res.json()["message"]["content"]
                return {"status": "success", "message": "Connection successful!", "response": content}
            else:
                return {"status": "error", "message": f"Ollama API returned HTTP status {res.status_code}"}
                
        elif provider == "gemini":
            if not api_key:
                return {"status": "error", "message": "API Key is missing."}
            
            gemini_model = model if model else "gemini-1.5-flash"
            url = f"{base_url}/models/{gemini_model}:generateContent?key={api_key}"
            payload = {
                "contents": [{"role": "user", "parts": [{"text": "ping"}]}],
                "generationConfig": {"maxOutputTokens": 50}
            }
            logger.info(f"Test Connection Request - URL: {base_url}/models/{gemini_model}:generateContent")
            res = requests.post(url, json=payload, timeout=10)
            logger.info(f"Test Connection Response - Status Code: {res.status_code}")
            if res.status_code == 200:
                data = res.json()
                try:
                    candidates = data.get("candidates", [])
                    if not candidates:
                        return {"status": "error", "message": "No candidates returned by Gemini API."}
                    
                    content_obj = candidates[0].get("content", {})
                    parts = content_obj.get("parts", [])
                    if parts:
                        content = parts[0].get("text", "")
                        return {"status": "success", "message": "Connection successful!", "response": content}
                    else:
                        finish_reason = candidates[0].get("finishReason", "UNKNOWN")
                        return {
                            "status": "success", 
                            "message": f"Connection successful! (Note: Thinking/response token limit reached. Finish reason: {finish_reason})", 
                            "response": f"Raw JSON response: {res.text}"
                        }
                except Exception as e:
                    return {"status": "error", "message": f"Failed to parse response: {e}. Raw: {res.text}"}
            else:
                return {"status": "error", "message": f"Gemini API returned HTTP status {res.status_code}: {res.text}"}
                
    except Exception as e:
        logger.error(f"Test Connection Exception: {e}")
        return {"status": "error", "message": f"Exception encountered: {str(e)}"}
        
    return {"status": "error", "message": "Unsupported configuration settings."}

def rule_based_offline_parser(user_text: str) -> str:
    """Offline backup command router using simple phrase matching."""
    text = user_text.lower().strip()
    
    # 1. Check if memory rule match
    mem_result = memory.check_for_memory_update(user_text)
    if mem_result:
        return mem_result
        
    # 2. Check App launch
    for verb in ["open", "launch", "start"]:
        if text.startswith(verb):
            app = text.replace(verb, "").strip()
            success = app_launcher.find_and_launch_app(app)
            if success:
                return f"Opening {app} offline. [COMMAND: OPEN_APP, TARGET: {app}]"
                
    # 3. Check Music controls
    if any(k in text for k in ["play music", "pause music", "next song", "previous song", "volume up", "volume down", "mute volume"]):
        result = music.execute_music_command(text)
        return f"{result} [COMMAND: MEDIA_CONTROL, TARGET: {text}]"
        
    # 4. Check Tasks
    if "add task" in text or "remind me to" in text:
        title = text.replace("add task", "").replace("remind me to", "").strip()
        database.add_task(title)
        return f"Added '{title}' to your task list offline. [COMMAND: ADD_TASK, TITLE: {title}]"

    return "I'm currently offline or my LLM API keys are not configured in the Settings. Please check settings to unlock full features."

def parse_and_execute_commands(llm_response: str) -> str:
    """Parses response for [COMMAND: ...] tokens and runs matching Python skills."""
    # Find all commands matching: [COMMAND: KEY, ARG1: VAL1, ARG2: VAL2...]
    cmd_pattern = r"\[COMMAND:\s*([A-Z_]+),\s*([^\]]+)\]"
    matches = re.findall(cmd_pattern, llm_response)
    
    clean_response = re.sub(r"\[COMMAND:.*?\]", "", llm_response).strip()
    
    for cmd_type, arg_str in matches:
        # Parse arguments e.g., "TARGET: chrome" or "TITLE: buy milk, PRIORITY: High"
        args = {}
        arg_parts = re.split(r",\s*(?=[A-Z_]+:)", arg_str)
        for part in arg_parts:
            if ":" in part:
                k, v = part.split(":", 1)
                args[k.strip()] = v.strip()
                
        logger.info(f"LLM dispatched command: {cmd_type} with arguments {args}")
        
        try:
            if cmd_type == "OPEN_APP":
                target = args.get("TARGET")
                if target:
                    app_launcher.find_and_launch_app(target)
                    
            elif cmd_type == "MEDIA_CONTROL":
                target = args.get("TARGET")
                if target:
                    music.execute_music_command(target)
                    
            elif cmd_type == "WEB_SEARCH":
                query = args.get("QUERY")
                if query:
                    # Run search and append results back
                    search_results = web_search.search_web_and_summarize(query)
                    # We can send search result markdown directly to Chat log
                    send_ui_event("search_results", search_results)
                        
            elif cmd_type == "ADD_TASK":
                title = args.get("TITLE")
                priority = args.get("PRIORITY", "Medium")
                cat = args.get("CATEGORY", "General")
                if title:
                    database.add_task(title, priority=priority, category=cat)
                    
            elif cmd_type == "ADD_REMINDER":
                msg = args.get("MSG")
                time_str = args.get("TIME")
                if msg and time_str:
                    database.add_reminder(msg, time_str)
                    
            elif cmd_type == "TELEGRAM_SEND":
                msg = args.get("MSG")
                from backend.modules.messaging import send_telegram_message
                send_telegram_message(msg)
                
            elif cmd_type == "SMS_SEND":
                msg = args.get("MSG")
                recipient = args.get("RECIPIENT", "")
                from backend.modules.messaging import send_sms
                send_sms(msg, recipient)
                
            elif cmd_type == "WHATSAPP_SEND":
                recipient = args.get("RECIPIENT")
                msg = args.get("MSG")
                from backend.modules.messaging import send_whatsapp_message
                send_whatsapp_message(recipient, msg)
                
            elif cmd_type == "CALENDAR_VIEW":
                date_val = args.get("DATE", "today")
                from backend.modules.calendar import get_calendar_summary
                summary = get_calendar_summary(date_val)
                send_ui_event("calendar_view", summary)
                    
            elif cmd_type == "CALENDAR_ADD":
                title = args.get("TITLE")
                start = args.get("START")
                dur = int(args.get("DURATION_MINS", "60"))
                from backend.modules.calendar import add_calendar_event
                add_calendar_event(title, start, dur)
                
            elif cmd_type == "CALENDAR_DELETE":
                title = args.get("TITLE")
                from backend.modules.calendar import delete_calendar_event
                delete_calendar_event(title)
                
        except Exception as e:
            logger.error(f"Error executing dispatched command {cmd_type}: {e}")
            
    return clean_response

async def process_text_interaction(user_input: str) -> str:
    """Processes message sent via dashboard input, returns assistant's spoken text."""
    # 1. Save user query in DB
    database.add_chat_msg("user", user_input)
    
    # 2. Check if text is a memory command locally
    mem_feedback = memory.check_for_memory_update(user_input)
    if mem_feedback:
        database.add_chat_msg("assistant", mem_feedback)
        voice.speak(mem_feedback)
        return mem_feedback
        
    # 3. Pull context history
    history = database.get_chat_history(limit=12)
    
    # Format messages array
    messages = [{"role": "system", "content": build_system_prompt()}]
    for msg in history:
        messages.append({"role": msg["role"], "content": msg["content"]})
        
    # 4. Request completion
    response_text = call_llm_api(messages)
    
    if not response_text:
        # Fallback offline router
        response_text = rule_based_offline_parser(user_input)
        
    # 5. Extract commands and run skills
    speech_output = parse_and_execute_commands(response_text)
    
    # 6. Save assistant response
    database.add_chat_msg("assistant", speech_output)
    
    # 7. Speak response aloud
    voice.speak(speech_output)
    
    return speech_output

def process_voice_interaction(user_input: str) -> bool:
    """
    Handles voice query loop. Returns True if Billae should keep listening,
    and False if conversation is finished.
    """
    # 1. Fetch system prompt
    database.add_chat_msg("user", user_input)
    
    mem_feedback = memory.check_for_memory_update(user_input)
    if mem_feedback:
        database.add_chat_msg("assistant", mem_feedback)
        voice.speak(mem_feedback)
        return True
        
    history = database.get_chat_history(limit=10)
    
    messages = [{"role": "system", "content": build_system_prompt()}]
    for msg in history:
        messages.append({"role": msg["role"], "content": msg["content"]})
        
    response_text = call_llm_api(messages)
    if not response_text:
        response_text = rule_based_offline_parser(user_input)
        
    speech_output = parse_and_execute_commands(response_text)
    database.add_chat_msg("assistant", speech_output)
    
    # Speak response
    voice.speak(speech_output)
    
    # Check if conversation is closed
    lowercase_input = user_input.lower()
    if any(bye in lowercase_input for bye in ["goodbye", "go to sleep", "bye", "stop listening", "quit"]):
        return False
        
    return True
