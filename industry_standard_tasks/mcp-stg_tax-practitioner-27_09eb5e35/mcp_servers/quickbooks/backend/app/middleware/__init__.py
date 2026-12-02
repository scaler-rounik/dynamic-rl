"""Middleware package for the backend."""

from .basic_auth import basic_auth_middleware

__all__ = ["basic_auth_middleware"]
