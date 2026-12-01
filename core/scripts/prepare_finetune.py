"""Curate live interaction logs into chat-tuning JSONL dataset for LFM3."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.scripts import config
def main() -> int:
    if not config.SESSION_LOG_FILE_PATH.exists():
        print(f"No session interaction log found at {config.SESSION_LOG_FILE_PATH} yet.")
        return 0

    records: list[dict] = []
    for line in config.SESSION_LOG_FILE_PATH.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        item = json.loads(line)
        user_text = str(item.get("user_text", "")).strip()
        assistant_text = str(item.get("assistant_text", "")).strip()
        if not user_text or not assistant_text:
            continue
        records.append(
            {
                "messages": [
                    {"role": "system", "content": config.PERSONA_LULU_SYSTEM_PROMPT},
                    {"role": "user", "content": user_text},
                    {"role": "assistant", "content": assistant_text},
                ],
                "metadata": {
                    "priority": item.get("priority"),
                    "product_ids": item.get("product_ids", []),
                    "ttfa_ms": item.get("ttfa_ms"),
                },
            }
        )

    config.FINETUNE_DATASET_PATH.parent.mkdir(parents=True, exist_ok=True)
    with config.FINETUNE_DATASET_PATH.open("w", encoding="utf-8") as handle:
        for rec in records:
            handle.write(json.dumps(rec, ensure_ascii=False) + "\n")

    print(f"Exported {len(records)} curated examples to {config.FINETUNE_DATASET_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
