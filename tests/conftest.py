"""Pytest configuration ensuring deterministic non-audio-hardware test execution."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import config

config.AUDIO_PLAYBACK_ENABLED = False
