from backend import database
from backend.app import logger

def add_new_task(title: str, description: str = "", priority: str = "Medium", deadline: str = "", category: str = "General") -> str:
    """Adds a task and returns a spoken success string."""
    tid = database.add_task(title, description, priority, deadline, category)
    logger.info(f"Task {tid} created successfully.")
    return f"Created task: '{title}' with {priority} priority."

def get_tasks_summary() -> str:
    """Returns a readable list of pending tasks."""
    tasks = database.get_tasks("Pending")
    if not tasks:
        return "You have no pending tasks right now."
        
    summary = "Here are your pending tasks:\n"
    for i, t in enumerate(tasks, 1):
        dl_str = f" (Deadline: {t['deadline']})" if t['deadline'] else ""
        summary += f"{i}. {t['title']} [{t['priority']} - {t['category']}]{dl_str}\n"
    return summary

def mark_task_done_by_title(title: str) -> str:
    """Fuzzy searches pending tasks by title and marks the match as Completed."""
    tasks = database.get_tasks("Pending")
    match = None
    for t in tasks:
        if title.lower() in t['title'].lower():
            match = t
            break
            
    if not match:
        return f"I couldn't find any pending task named '{title}'."
        
    database.update_task_status(match['id'], "Completed")
    logger.info(f"Task '{match['title']}' marked as Completed.")
    return f"Marked task '{match['title']}' as completed."
