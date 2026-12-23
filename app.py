"""Root ASGI entrypoint for RescueSync AI (Vercel and root uvicorn runs)."""
from backend.main import app

__all__ = ["app"]
