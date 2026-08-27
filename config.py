import os

class Config:
    LLM_MODEL = "llama3.2"
    OLLAMA_BASE_URL = os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434")

    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-secret-change-me")

    DATA_DIR = "data"
    USERS_FILE = os.path.join(DATA_DIR, "users.json")
    SESSIONS_DIR = os.path.join(DATA_DIR, "sessions")
    CHECKPOINT_DB = os.path.join(DATA_DIR, "checkpoints.sqlite")
    MESSAGES_FILE = "messages.json"

    QUESTIONS_PER_SESSION = 5

    # Default admin login — change before deploying anywhere real.
    ADMIN_USERNAME = os.environ.get("ADMIN_USERNAME", "admin")
    ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "calmspace123")
