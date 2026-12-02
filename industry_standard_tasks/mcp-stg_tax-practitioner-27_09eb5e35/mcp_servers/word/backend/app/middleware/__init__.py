"""Middleware package for the MS Word API."""

from app.middleware.basic_auth import basic_auth_middleware

__all__ = ["basic_auth_middleware"]
