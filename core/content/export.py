# Pemotongan video per beat untuk mode Rekam Konten (F8-01). Dipulihkan atas permintaan admin.
# Membaca rec_start_ms dan rec_end_ms dari content_plan_items, lalu memanggil ffmpeg.
# Argumen ffmpeg dikirim sebagai list, tanpa shell.
from __future__ import annotations

import re
import subprocess
from pathlib import Path

from core.content.views import get_plan

_UNSAFE = re.compile(r'[^A-Za-z0-9._ -]+')


def _safe_name(text):
    cleaned = _UNSAFE.sub('_', text).strip(' ._')
    return cleaned[:80] or 'beat'


def export_beats(session_id, source_video, out_dir, ffmpeg='ffmpeg'):
    src = Path(source_video)
    if not src.is_file():
        return [{'ok': False, 'error': f'video sumber tidak ditemukan: {src}'}]

    dest = Path(out_dir)
    dest.mkdir(parents=True, exist_ok=True)

    results = []
    for item in get_plan(session_id):
        start_ms = item.get('rec_start_ms')
        end_ms = item.get('rec_end_ms')
        if start_ms is None or end_ms is None or end_ms <= start_ms:
            results.append({'ok': False, 'id': item['id'], 'error': 'rentang waktu belum lengkap atau tidak valid'})
            continue

        out_file = dest / f"s{session_id}_{item['urutan']:02d}_{item['id']}_{_safe_name(item['judul'])}.mp4"
        cmd = [
            ffmpeg, '-y', '-hide_banner', '-loglevel', 'error',
            '-i', str(src),
            '-ss', f'{start_ms / 1000:.3f}',
            '-to', f'{end_ms / 1000:.3f}',
            '-c:v', 'libx264', '-preset', 'medium', '-crf', '20',
            '-c:a', 'aac', '-b:a', '192k',
            str(out_file),
        ]
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=3600,
                                  creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except (OSError, subprocess.TimeoutExpired) as exc:
            results.append({'ok': False, 'id': item['id'], 'error': str(exc)})
            continue

        if proc.returncode == 0:
            results.append({'ok': True, 'id': item['id'], 'file': str(out_file)})
        else:
            results.append({'ok': False, 'id': item['id'], 'error': (proc.stderr or 'ffmpeg gagal').strip()[:500]})

    return results
