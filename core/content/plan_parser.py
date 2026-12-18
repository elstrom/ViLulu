# Parser baris perintah PLAN| dari Lulu (mode rekam konten). F3-01.
# Format: PLAN|tambah|judul|catatan | PLAN|status|id|status | PLAN|urutan|id|posisi
from __future__ import annotations

from typing import Any


PLAN_REV = [0]


def bump_plan_rev() -> None:
    PLAN_REV[0] += 1


def _lit(value: Any) -> str:
    return chr(39) + str(value).replace(chr(39), chr(39) * 2) + chr(39)


def parse_plan_commands(raw: str) -> list[dict[str, Any]]:
    cmds: list[dict[str, Any]] = []
    for line in raw.splitlines():
        s = line.strip()
        if not s.startswith('PLAN|'):
            continue
        op = s.split('|', 2)[1].strip().lower()
        if op == 'tambah':
            parts = s.split('|', 3)
            judul = parts[2].strip() if len(parts) > 2 else ''
            catatan = parts[3].strip() if len(parts) > 3 else ''
            if judul:
                cmds.append({'op': 'tambah', 'judul': judul[:200], 'catatan': catatan[:1000]})
            continue
        if op == 'sql':
            stmt = s.split('|', 2)[2].strip() if s.count('|') >= 2 else ''
            if stmt:
                cmds.append({'op': 'sql', 'stmt': stmt})
            continue
        if op == 'ubah':
            parts = s.split('|', 4)
            if len(parts) >= 4 and parts[2].strip().isdigit() and parts[3].strip():
                catatan = parts[4].strip() if len(parts) > 4 else ''
                cmds.append({'op': 'ubah', 'id': int(parts[2].strip()), 'judul': parts[3].strip()[:200], 'catatan': catatan[:1000]})
            continue
        parts = s.split('|', 3)
        if len(parts) < 3 or not parts[2].strip().isdigit():
            continue
        item_id = int(parts[2].strip())
        if op == 'hapus':
            cmds.append({'op': 'hapus', 'id': item_id})
            continue
        val = parts[3].strip() if len(parts) > 3 else ''
        if op == 'status' and val:
            cmds.append({'op': 'status', 'id': item_id, 'status': val[:40]})
        elif op == 'urutan' and val.isdigit():
            cmds.append({'op': 'urutan', 'id': item_id, 'posisi': int(val)})
    return cmds


def load_plan_text(session_id: str) -> str:
    # Baca plan sesi dari admin.db untuk bagian dinamis prompt. Gagal diam-diam: hasilnya kosong.
    import os
    import sqlite3
    from core.scripts import config

    db_path = str(config.ADMIN_DB_PATH)
    if not os.path.exists(db_path):
        return ''
    try:
        conn = sqlite3.connect(db_path)
        try:
            rows = conn.execute(
                'SELECT id, urutan, judul, catatan, status FROM content_plan_items WHERE session_id = ? ORDER BY urutan, id',
                (session_id,),
            ).fetchall()
        finally:
            conn.close()
    except Exception:
        return ''
    head = 'session_id=' + str(session_id) + ' (pakai ini untuk PLAN|sql)\n'
    body = '\n'.join(f'id={rid} | {urutan}. {judul} | {catatan} | {status}' for rid, urutan, judul, catatan, status in rows)
    return head + (body if body else '(plan masih kosong)')


def plan_command_sql(session_id: str, cmd: dict[str, Any]) -> str:
    sid = _lit(session_id)
    if cmd['op'] == 'tambah':
        return (
            'INSERT INTO content_plan_items (session_id, urutan, judul, catatan, status, version) '
            'VALUES (' + sid + ', (SELECT COALESCE(MAX(urutan), 0) + 1 FROM content_plan_items WHERE session_id = ' + sid + '), '
            + _lit(cmd['judul']) + ', ' + _lit(cmd['catatan']) + ', ' + _lit('belum') + ', 1)'
        )
    if cmd['op'] == 'sql':
        return cmd['stmt']
    if cmd['op'] == 'hapus':
        return 'DELETE FROM content_plan_items WHERE id = ' + str(cmd['id']) + ' AND session_id = ' + sid
    if cmd['op'] == 'ubah':
        return ('UPDATE content_plan_items SET judul = ' + _lit(cmd['judul']) + ', catatan = ' + _lit(cmd['catatan'])
                + ', version = version + 1 WHERE id = ' + str(cmd['id']) + ' AND session_id = ' + sid)
    if cmd['op'] == 'status':
        return ('UPDATE content_plan_items SET status = ' + _lit(cmd['status']) + ', version = version + 1 '
                'WHERE id = ' + str(cmd['id']) + ' AND session_id = ' + sid)
    return ('UPDATE content_plan_items SET urutan = ' + str(cmd['posisi']) + ', version = version + 1 '
            'WHERE id = ' + str(cmd['id']) + ' AND session_id = ' + sid)


def next_pending_item(session_id):
    import os
    import sqlite3
    from core.scripts import config

    db_path = str(config.ADMIN_DB_PATH)
    if not os.path.exists(db_path):
        return None
    try:
        conn = sqlite3.connect(db_path)
        try:
            row = conn.execute(
                "SELECT id, urutan, judul, catatan FROM content_plan_items WHERE session_id = ? AND status = 'belum' ORDER BY urutan, id LIMIT 1",
                (session_id,),
            ).fetchone()
        finally:
            conn.close()
    except Exception:
        return None
    if not row:
        return None
    return {"id": row[0], "urutan": row[1], "judul": row[2], "catatan": row[3]}
