import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

JWT_SECRET_KEY = (
    os.getenv("JWT_SECRET_KEY")
    or os.getenv("JWT_SECRET")
    or os.getenv("SECRET_KEY")
)
if not JWT_SECRET_KEY:
    raise RuntimeError(
        "JWT secret is not configured. Set JWT_SECRET_KEY in .env "
        "(copy .env.example to .env)."
    )

JWT_ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "10080"))

# OpenAI (Responses API). Keys come from .env only; never from the frontend.
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

# Configurable limits
MAX_CHAT_HISTORY = int(os.getenv("MAX_CHAT_HISTORY", "20"))
MAX_MENU_RESULTS = int(os.getenv("MAX_MENU_RESULTS", "25"))
MAX_OUTPUT_TOKENS = int(os.getenv("MAX_OUTPUT_TOKENS", "500"))
MAX_TOOL_CALLS_PER_MESSAGE = int(os.getenv("MAX_TOOL_CALLS_PER_MESSAGE", "10"))