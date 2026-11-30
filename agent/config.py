import os
from dotenv import load_dotenv

load_dotenv()

SAAS_API_BASE_URL: str = os.getenv("SAAS_API_BASE_URL", "http://localhost:8000").rstrip("/")
API_KEY: str = os.getenv("API_KEY", "")
LLM_MODEL: str = os.getenv("LLM_MODEL", "llama-3.3-70b-versatile")
HTTP_TIMEOUT: float = float(os.getenv("HTTP_TIMEOUT", "10.0"))
