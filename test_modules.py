# Billae Test Verification Suite
import os
import sys
import unittest
import datetime

# Add workspace directory to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from backend import database
from backend.config import Config, encrypt_val, decrypt_val
from backend.modules import app_launcher, music, web_search, memory, llm

class TestBillaeCore(unittest.TestCase):
    
    @classmethod
    def setUpClass(cls):
        # Use a temporary test database
        cls.orig_db_path = Config.DB_PATH
        Config.DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "test_billae.db")
        database.init_db()
        # Backup original key if exists
        cls.orig_key_bytes = None
        if os.path.exists(".billae_key"):
            try:
                with open(".billae_key", "rb") as f:
                    cls.orig_key_bytes = f.read()
            except Exception:
                pass

    @classmethod
    def tearDownClass(cls):
        # Restore database path and clean up test db
        Config.DB_PATH = cls.orig_db_path
        if os.path.exists("test_billae.db"):
            try:
                os.remove("test_billae.db")
            except Exception:
                pass
        # Clean up test key
        if os.path.exists(".billae_key"):
            try:
                os.remove(".billae_key")
            except Exception:
                pass
        # Restore original key
        if cls.orig_key_bytes is not None:
            try:
                with open(".billae_key", "wb") as f:
                    f.write(cls.orig_key_bytes)
            except Exception:
                pass

    def test_01_encryption(self):
        secret = "my-super-secret-api-key"
        encrypted = encrypt_val(secret)
        self.assertNotEqual(secret, encrypted)
        decrypted = decrypt_val(encrypted)
        self.assertEqual(secret, decrypted)

    def test_02_database_settings(self):
        database.set_setting("test_key", "hello-world", encrypt=False)
        self.assertEqual(database.get_setting("test_key"), "hello-world")
        
        # Test encrypted settings
        database.set_setting("secure_key", "password123", encrypt=True)
        # Verify it decrypts correctly internally
        self.assertEqual(database.get_setting("secure_key"), "password123")
        
        # Verify it masks value in get_all_settings for frontend security
        all_settings = database.get_all_settings()
        self.assertEqual(all_settings["secure_key"], "********")

    def test_03_tasks(self):
        task_id = database.add_task("Buy groceries", "Milk and honey", "High", "2026-06-30", "Shopping")
        self.assertIsNotNone(task_id)
        
        tasks = database.get_tasks("Pending")
        self.assertTrue(any(t['title'] == "Buy groceries" for t in tasks))
        
        database.update_task_status(task_id, "Completed")
        pending_tasks = database.get_tasks("Pending")
        self.assertFalse(any(t['id'] == task_id for t in pending_tasks))

    def test_04_reminders(self):
        now_str = datetime.datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
        rem_id = database.add_reminder("Water plants", now_str, "daily")
        self.assertIsNotNone(rem_id)
        
        rems = database.get_active_reminders()
        self.assertTrue(any(r['message'] == "Water plants" for r in rems))
        
        database.update_reminder_status(rem_id, "Triggered")
        active_rems = database.get_active_reminders()
        self.assertFalse(any(r['id'] == rem_id for r in active_rems))

    def test_05_memory(self):
        memory.remember_fact("girlfriend", "Anjali", "relationship")
        self.assertEqual(memory.retrieve_fact("girlfriend"), "Anjali")
        
        summary = memory.get_all_memories_summary()
        self.assertIn("girlfriend", summary.lower())
        self.assertIn("anjali", summary.lower())
        
        # Check rule parser matches
        feedback = memory.check_for_memory_update("My girlfriend's name is Anjali. Remember that.")
        self.assertIsNotNone(feedback)
        self.assertIn("girlfriend is anjali", feedback.lower())

    def test_06_app_launcher_fallback(self):
        # We test that execute_launch_command parses properly
        res = app_launcher.execute_launch_command("open chrome")
        self.assertIn("Opening chrome", res)

    def test_07_music_emulation(self):
        res = music.execute_music_command("play song")
        self.assertEqual(res, "Toggled playback.")

    def test_08_web_search_scraping(self):
        # Run a small search mock or query (without blocking)
        res = web_search.search_duckduckgo("python programming", num_results=1)
        # Should return a list (empty if offline, or parsed items if online)
        self.assertIsInstance(res, list)

    def test_09_llm_prompt_building(self):
        prompt = llm.build_system_prompt()
        self.assertIn("Billae", prompt)
        self.assertIn("girlfriend", prompt.lower())

    def test_10_llm_gemini_fallback(self):
        orig_provider = database.get_setting("llm_provider")
        orig_key = database.get_setting("gemini_api_key")
        
        try:
            database.set_setting("llm_provider", "gemini")
            database.set_setting("gemini_api_key", "")
            res = llm.call_llm_api([{"role": "user", "content": "hello"}])
            self.assertTrue(res.startswith("Error:"))
        finally:
            if orig_provider:
                database.set_setting("llm_provider", orig_provider)
            if orig_key:
                database.set_setting("gemini_api_key", orig_key)

if __name__ == "__main__":
    unittest.main()
