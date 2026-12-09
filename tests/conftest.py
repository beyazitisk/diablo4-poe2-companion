from __future__ import annotations

import os

# Force Qt offscreen platform during all pytest runs so UI tests NEVER pop up windows
# on the developer's / player's desktop monitors while testing.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
