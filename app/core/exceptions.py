from __future__ import annotations


class AppError(Exception):
    """Base application exception."""


class RequestError(AppError):
    """Raised when an HTTP request fails."""


class ParseError(AppError):
    """Raised when parsing store data fails."""


class StoreBlockedError(RequestError):
    """Raised when a store appears to block requests."""
