# Smoke test: target Gemini tersimpan di admin.db, ter-load saat init ulang, dan live replacement.
# Memakai DB sementara (config.ADMIN_DB_PATH di-patch) sehingga data/admin.db utama tidak tersentuh.
import pytest
from core.scripts import config
from core.db import admin_db

URL_A = 'https://gemini.google.com/app/abc'
URL_B = 'https://gemini.google.com/app/new'


@pytest.fixture
def isolated_db(tmp_path, monkeypatch):
    db = tmp_path / 'admin_smoke.db'
    monkeypatch.setattr(config, 'ADMIN_DB_PATH', db)
    monkeypatch.setattr(config, 'WMB_RELAY_TAB_TARGET', 'ENV_DEFAULT')
    return db


def test_1_save_writes_to_admin_db(isolated_db):
    admin_db.set_gemini_tab_target(URL_A)
    assert isolated_db.exists()
    assert admin_db.has_system_state(admin_db.GEMINI_TAB_TARGET_KEY)
    assert admin_db.get_system_state(admin_db.GEMINI_TAB_TARGET_KEY) == URL_A


def test_2_reinit_loads_db_over_env(isolated_db):
    admin_db.set_gemini_tab_target(URL_A)
    # simulasi restart: env masih berisi nilai lama
    config.WMB_RELAY_TAB_TARGET = 'ENV_DEFAULT'
    from core.llm.gemini_web_client import GeminiWebRelayClient
    client = GeminiWebRelayClient(tab_target=admin_db.get_gemini_tab_target())
    assert client.tab_target == URL_A


def test_3_live_replacement_and_clear(isolated_db):
    from core.llm.gemini_web_client import GeminiWebRelayClient
    client = GeminiWebRelayClient(tab_target=admin_db.get_gemini_tab_target())
    admin_db.set_gemini_tab_target(URL_B)
    client.set_tab_target(URL_B)
    assert client.tab_target == URL_B
    # kosongkan: harus tersimpan kosong, bukan kembali ke env
    admin_db.set_gemini_tab_target('')
    client.set_tab_target('')
    assert client.tab_target == ''
    assert admin_db.get_gemini_tab_target() == ''