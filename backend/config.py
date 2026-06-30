import os
import base64
from Crypto.Cipher import AES
from Crypto.Random import get_random_bytes
from Crypto.Util.Padding import pad, unpad

# Workspace directory
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(BASE_DIR, "billae.db")
KEY_FILE = os.path.join(BASE_DIR, ".billae_key")

def get_encryption_key():
    """Gets or creates a local AES key for settings encryption."""
    if os.path.exists(KEY_FILE):
        with open(KEY_FILE, "rb") as f:
            return f.read()
    else:
        key = get_random_bytes(32) # AES-256
        with open(KEY_FILE, "wb") as f:
            f.write(key)
        # On Windows, try to hide the file
        try:
            import ctypes
            ctypes.windll.kernel32.SetFileAttributesW(KEY_FILE, 2) # FILE_ATTRIBUTE_HIDDEN
        except Exception:
            pass
        return key

def encrypt_val(plain_text: str) -> str:
    """Encrypts a string value using AES-256-CBC."""
    if not plain_text:
        return ""
    key = get_encryption_key()
    iv = get_random_bytes(16)
    cipher = AES.new(key, AES.MODE_CBC, iv)
    ct_bytes = cipher.encrypt(pad(plain_text.encode('utf-8'), AES.block_size))
    # Combine iv + ciphertext and encode in base64
    combined = iv + ct_bytes
    return base64.b64encode(combined).decode('utf-8')

def decrypt_val(cipher_text: str) -> str:
    """Decrypts an AES-256-CBC encrypted string."""
    if not cipher_text:
        return ""
    try:
        key = get_encryption_key()
        combined = base64.b64decode(cipher_text.encode('utf-8'))
        iv = combined[:16]
        ct = combined[16:]
        cipher = AES.new(key, AES.MODE_CBC, iv)
        pt_bytes = unpad(cipher.decrypt(ct), AES.block_size)
        return pt_bytes.decode('utf-8')
    except Exception as e:
        print(f"Decryption failed: {e}")
        return ""

class Config:
    DB_PATH = DB_PATH
    PORT = 8000
    HOST = "127.0.0.1"
