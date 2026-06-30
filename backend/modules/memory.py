from backend import database
from backend.app import logger

def remember_fact(entity_key: str, entity_value: str, memory_type: str = 'fact'):
    """Stores or updates a memory entity (e.g. 'girlfriend' -> 'Anjali')."""
    logger.info(f"Remembering: {entity_key} = {entity_value} (Type: {memory_type})")
    database.store_memory(entity_key, entity_value, memory_type)

def retrieve_fact(entity_key: str, default: str = "") -> str:
    """Retrieves a memory value for a specific key."""
    return database.get_memory(entity_key, default)

def forget_fact(entity_key: str):
    """Deletes a stored memory entity."""
    logger.info(f"Forgetting memory key: {entity_key}")
    database.delete_memory(entity_key)

def get_all_memories_summary() -> str:
    """Compiles all stored memories into a formatted text block for prompt injection."""
    memories = database.get_all_memories()
    if not memories:
        return "No specific facts remembered about the user yet."
        
    summary = "FACTS REMEMBERED ABOUT USER:\n"
    for m in memories:
        summary += f"- {m['entity_key']}: {m['entity_value']} (Category: {m['entity_type']})\n"
    return summary

def check_for_memory_update(user_text: str) -> str:
    """
    Analyses user input text for explicit commands to remember relationships or facts.
    Returns a success message if a memory was registered, otherwise returns None.
    Example: 'My girlfriend's name is Anjali. Remember that.'
    """
    text = user_text.lower().replace("'s", "").strip()
    
    # Quick regex or rule-based parser for explicit memory additions
    # (The LLM will also dynamically parse memory, but local rules provide a fast fallback)
    import re
    
    # Pattern: "my X's name is Y" or "my X is Y" + "remember that" or "remember my X is Y"
    m1 = re.search(r"my\s+([a-zA-Z\s]+)\s+name\s+is\s+([a-zA-Z\s]+)", text)
    m2 = re.search(r"my\s+([a-zA-Z\s]+)\s+is\s+([a-zA-Z\s]+)", text)
    m3 = re.search(r"remember\s+that\s+my\s+([a-zA-Z\s]+)\s+is\s+([a-zA-Z\s]+)", text)
    
    match = m1 or m3 or m2
    if match and ("remember" in text or "girlfriend" in text or "mom" in text or "dad" in text or "brother" in text or "sister" in text or "friend" in text):
        key = match.group(1).strip()
        val = match.group(2).strip()
        
        # Clean up key words (e.g. "girlfriend's name" -> "girlfriend")
        key = key.replace("'s name", "").replace("name of my", "").strip()
        
        # Determine memory type
        mem_type = 'fact'
        if any(r in key for r in ["girlfriend", "boyfriend", "mom", "dad", "mother", "father", "brother", "sister", "friend", "wife", "husband"]):
            mem_type = 'relationship'
            
        remember_fact(key, val, mem_type)
        return f"I will remember that your {key} is {val}."
        
    return None
