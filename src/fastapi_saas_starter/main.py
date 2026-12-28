"""ASGI entry point: ``uvicorn fastapi_saas_starter.main:app --reload``."""

from .api import create_app

app = create_app()

__all__ = ["app"]
