# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 NewHuman
# Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md
"""Single source of truth for version, author and licensing metadata."""

from __future__ import annotations

__version__ = "0.17.13"

VERSION_DISPLAY = f"NewHuman v{__version__}"

AUTHOR = "Weiqi Song"
COPYRIGHT = "Copyright (c) 2026 NewHuman. All rights reserved."

LICENSE_ID = "AGPL-3.0-or-later"
LICENSE_NAME = "GNU Affero General Public License v3.0 or later"

# Lines returned by /help and shown in the UI footer.
# Kept short: group chat clients wrap at roughly 30 columns.
HELP_HEADER = [
    VERSION_DISPLAY,
    "episodic persona runtime",
    f"author   {AUTHOR}",
    f"license  {LICENSE_ID}",
]
