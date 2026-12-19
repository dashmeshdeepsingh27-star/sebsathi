"""Entry point. Vercel finds the FastAPI `app` here; locally run `uvicorn app:app --reload`."""
from sebsathi.api import app  # noqa: F401
