# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 NewHuman
from __future__ import annotations

from enum import Enum


class ErrorCode(str, Enum):
    CONFIG_INVALID = "E_CONFIG_INVALID"
    PROVIDER_UNCONFIGURED = "E_PROVIDER_UNCONFIGURED"
    LOCK_TIMEOUT = "E_LOCK_TIMEOUT"
    DUPLICATE = "E_DUPLICATE"
    RATE_LIMITED = "E_RATE_LIMITED"
    BLOCKED = "E_BLOCKED"
    LLM_UPSTREAM = "E_LLM_UPSTREAM"
    POST_FAILED = "E_POST_FAILED"
    MEDIA_UNSUPPORTED = "E_MEDIA_UNSUPPORTED"
    PROTOCOL = "E_PROTOCOL"
    NOT_FOUND = "E_NOT_FOUND"
    CONFLICT = "E_CONFLICT"
    INTERNAL = "E_INTERNAL"


class AppError(Exception):
    def __init__(self, code: ErrorCode, message: str, status: int = 400, retryable: bool = False):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status
        self.retryable = retryable
