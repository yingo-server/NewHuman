# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 NewHuman
"""Systemd-friendly logging.

One line per event on stderr: ``LEVEL logger: key=value ...``.
journald adds the timestamp, unit and PID, so we do not duplicate them.
"""
from __future__ import annotations

import logging
import os
import sys


def setup_logging(level: str | None = None) -> None:
    lvl = (level or os.getenv("NEWHUMAN_LOG_LEVEL", "INFO")).upper()
    logging.basicConfig(
        stream=sys.stderr,
        level=getattr(logging, lvl, logging.INFO),
        format="%(levelname)s %(name)s: %(message)s",
        force=True,
    )
