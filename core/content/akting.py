"""Status akting mode rekam. Diatur dari tag di balasan Lulu: [AKTING:ON] dan [AKTING:OFF]."""

import time

AKTING = {"on": False, "last_at": 0.0}


def apply_tags(raw: str) -> None:
    if not raw:
        return
    if "[AKTING:ON]" in raw and not AKTING["on"]:
        AKTING["on"] = True
        AKTING["last_at"] = time.monotonic()
    if "[AKTING:OFF]" in raw:
        AKTING["on"] = False
