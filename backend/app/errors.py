"""Structured, user-facing application errors."""

from __future__ import annotations

from typing import Any


class AppError(Exception):
    """An error that can be safely shown to the end user."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        hint: str = "",
        detail: str = "",
        status_code: int = 400,
        line: int | None = None,
        column: int | None = None,
        source_line: str | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.hint = hint
        self.detail = detail
        self.status_code = status_code
        self.line = line
        self.column = column
        self.source_line = source_line

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "code": self.code,
            "message": self.message,
            "hint": self.hint,
            "detail": self.detail,
        }
        if self.line is not None:
            payload["line"] = self.line
        if self.column is not None:
            payload["column"] = self.column
        if self.source_line is not None:
            payload["source_line"] = self.source_line
        return payload
