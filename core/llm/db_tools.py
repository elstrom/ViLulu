"""Akses SQL dari tag sql. Hak per tabel per sesi, statement hanya SELECT/INSERT/UPDATE/DELETE."""

from __future__ import annotations

import sqlite3
from typing import Any

from core.scripts import config
from core.telemetry.logger import get_logger

_log = get_logger('core.llm.db_tools')

NL = chr(10)

# 'r' = baca, 'w' = tulis. Tabel yang tidak tercantum tidak bisa diakses.
_RIGHTS = {
    'streaming': {
        'catalog': {
            'products': 'r',
            'products_fts': 'r',
            'faqs': 'r',
            'faqs_fts': 'r',
            'japan_kuji_releases': 'r',
        },
        'admin': {
            'viewer_memory': 'rw',
            'stream_notes': 'rw',
            'pending_queue': 'rw',
            'session_decisions': 'w',
            'content_plan_items': 'rw',
        },
    },
}

_DB_PATHS = {
    'catalog': config.CATALOG_DB_PATH,
    'admin': config.ADMIN_DB_PATH,
}

_ALLOWED_START = ('SELECT', 'INSERT', 'UPDATE', 'DELETE')
_SHADOW_SUFFIXES = ('_data', '_idx', '_docsize', '_config')


def _resolve(rights: dict[str, str], table: str) -> str:
    if table in rights:
        return table
    for name in rights:
        for suffix in _SHADOW_SUFFIXES:
            if table == name + suffix:
                return name
    return ''


def _make_authorizer(rights: dict[str, str], denied: list[str]):
    def authorize(action: int, arg1: Any, arg2: Any, dbname: Any, source: Any) -> int:
        if action == sqlite3.SQLITE_READ:
            name = _resolve(rights, str(arg1))
            if 'r' in rights.get(name, ''):
                return sqlite3.SQLITE_OK
            denied.append('baca tabel ' + str(arg1) + ' tidak diizinkan')
            return sqlite3.SQLITE_DENY
        if action in (sqlite3.SQLITE_INSERT, sqlite3.SQLITE_UPDATE, sqlite3.SQLITE_DELETE):
            name = _resolve(rights, str(arg1))
            if 'w' in rights.get(name, ''):
                return sqlite3.SQLITE_OK
            denied.append('tulis tabel ' + str(arg1) + ' tidak diizinkan')
            return sqlite3.SQLITE_DENY
        return sqlite3.SQLITE_OK
    return authorize


def _format_rows(cols: list[str], rows: list[tuple[Any, ...]]) -> str:
    if not rows:
        return 'hasil kosong (0 baris), kolom: ' + ', '.join(cols)
    lines = [' | '.join(cols)]
    for row in rows:
        lines.append(' | '.join('' if v is None else str(v) for v in row))
    return str(len(rows)) + ' baris' + NL + NL.join(lines)


def _write_log(db: str, query: str, status: str, result: str, error: str) -> None:
    try:
        conn = sqlite3.connect(str(config.ADMIN_DB_PATH), isolation_level=None)
        try:
            conn.execute(
                'INSERT INTO sql_logs (question_id, sql_query, status, result_summary, error_message) VALUES (NULL, ?, ?, ?, ?)',
                ('[' + db + '] ' + query, status, result, error),
            )
        finally:
            conn.close()
    except Exception as exc:
        _log.warning('sql_logs gagal ditulis: %s', exc)


def run_sql(db: str, query: str, session: str = 'streaming') -> str:
    if session not in _RIGHTS:
        return 'error: sesi tidak dikenal: ' + str(session)
    rights_by_db = _RIGHTS[session]
    if db not in rights_by_db:
        return 'error: sesi ' + session + ' tidak punya akses ke database ' + str(db)
    query = query.strip()
    if not query:
        return 'error: query kosong'
    first = query.split(None, 1)[0].upper()
    if first not in _ALLOWED_START:
        result = 'error: hanya SELECT, INSERT, UPDATE, DELETE yang diizinkan'
        _write_log(db, query, 'denied', result, result)
        return result
    denied: list[str] = []
    conn = sqlite3.connect(str(_DB_PATHS[db]), isolation_level=None)
    conn.set_authorizer(_make_authorizer(rights_by_db[db], denied))
    try:
        cur = conn.execute(query)
        if cur.description:
            cols = [d[0] for d in cur.description]
            result = _format_rows(cols, cur.fetchall())
        else:
            result = 'ok, ' + str(cur.rowcount) + ' baris berubah'
        status, error = 'success', ''
    except Exception as exc:
        if denied:
            status, error = 'denied', denied[0]
        else:
            status, error = 'error', str(exc)
        result = 'error: ' + error
    finally:
        conn.close()
    _write_log(db, query, status, result, error)
    return result