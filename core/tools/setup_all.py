# ViLulu installer and checker (Windows). Jalankan: python setup_all.py
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

# ---------------- CONFIG ----------------
ROOT = Path(__file__).resolve().parents[2]
VENV = ROOT / '.venv'
VENV_PY = VENV / 'Scripts' / 'python.exe'
REQ = ROOT / 'requirements.txt'
ENV_FILE = ROOT / '.env'
ENV_EXAMPLE = ROOT / '.env.example'
VBCABLE_URL = 'https://download.vb-audio.com/Download_CABLE/VBCABLE_Driver_Pack45.zip'
OLLAMA_ID = 'Ollama.Ollama'
MIN_PY = (3, 10)
# ----------------------------------------

problems = []


def ok(msg):
    print('[OK]   ' + msg)


def warn(msg):
    print('[WARN] ' + msg)


def fail(msg):
    print('[FAIL] ' + msg)


def info(msg):
    print('[..]   ' + msg)


def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True)


def read_env():
    env = {}
    if ENV_FILE.exists():
        for raw in ENV_FILE.read_text(encoding='utf-8').splitlines():
            line = raw.strip()
            if line and not line.startswith('#') and '=' in line:
                k, v = line.split('=', 1)
                env[k.strip()] = v.strip().strip('"').strip(chr(39))
    return env


# 1. Python
def check_python():
    v = sys.version_info
    if v[:2] >= MIN_PY:
        ok(f'Python {v.major}.{v.minor}.{v.micro}')
    else:
        fail(f'Butuh Python {MIN_PY[0]}.{MIN_PY[1]} atau lebih baru')
        problems.append('Install Python 3.10+ dari python.org dan centang Add to PATH')
        sys.exit(1)


# 2. Virtualenv + dependencies
def setup_venv():
    if not VENV_PY.exists():
        info(f'Membuat virtualenv di {VENV}')
        subprocess.run([sys.executable, '-m', 'venv', str(VENV)], check=True)
    ok('Virtualenv siap')

    if not REQ.exists():
        warn('requirements.txt tidak ditemukan')
        problems.append('Buat requirements.txt untuk daftar dependencies Python')
        return

    info('Install dependencies dari requirements.txt')
    subprocess.run([str(VENV_PY), '-m', 'pip', 'install', '-U', 'pip'])
    r = subprocess.run([str(VENV_PY), '-m', 'pip', 'install', '-r', str(REQ)])
    if r.returncode == 0:
        ok('Dependencies terinstall')
    else:
        fail('pip install gagal, lihat error di atas')
        problems.append('Perbaiki error pip lalu jalankan ulang setup_all.py')


# 3. VB-Cable
def cable_present():
    ps = 'Get-CimInstance Win32_SoundDevice | Select-Object -ExpandProperty Name'
    out = run(['powershell', '-NoProfile', '-Command', ps]).stdout.upper()
    return 'CABLE' in out


def check_vbcable():
    if cable_present():
        ok('VB-Cable terdeteksi (CABLE Input ada)')
        return

    warn('VB-Cable belum terpasang, mengunduh driver')
    tmp = Path(tempfile.mkdtemp(prefix='vbcable_'))
    zip_path = tmp / 'vbcable.zip'
    urllib.request.urlretrieve(VBCABLE_URL, str(zip_path))
    with zipfile.ZipFile(zip_path) as z:
        z.extractall(tmp)

    exe = tmp / 'VBCABLE_Setup_x64.exe'
    if not exe.exists():
        problems.append(f'Install VB-Cable manual dari folder {tmp}')
        return

    q = chr(39)
    ps = 'Start-Process -FilePath ' + q + str(exe) + q + ' -Verb RunAs -Wait'
    info('Menjalankan installer VB-Cable, setujui prompt Administrator')
    subprocess.run(['powershell', '-NoProfile', '-Command', ps])

    if cable_present():
        ok('VB-Cable terpasang')
    else:
        problems.append('VB-Cable belum terdeteksi. Restart PC lalu cek Sound settings')


# 4. Ollama + model
def check_ollama(env):
    if not shutil.which('ollama'):
        warn('Ollama belum ada, mencoba winget')
        subprocess.run(['winget', 'install', '-e', '--id', OLLAMA_ID,
                        '--accept-source-agreements', '--accept-package-agreements'])

    if not shutil.which('ollama'):
        problems.append('Install Ollama dari https://ollama.com lalu jalankan ulang setup_all.py')
        return
    ok('Ollama ditemukan')

    model = env.get('VILULU_OLLAMA_MODEL') or env.get('OLLAMA_MODEL')
    if not model:
        warn('Nama model belum diisi di .env (VILULU_OLLAMA_MODEL)')
        return

    lines = run(['ollama', 'list']).stdout.splitlines()
    names = [line.split()[0] for line in lines[1:] if line.strip()]
    if model in names:
        ok(f'Model {model} sudah ada')
    else:
        info(f'Menarik model {model}, ini bisa lama')
        subprocess.run(['ollama', 'pull', model])


# 5. .env
def check_env():
    if not ENV_FILE.exists():
        if ENV_EXAMPLE.exists():
            shutil.copy(ENV_EXAMPLE, ENV_FILE)
            warn('.env dibuat dari .env.example, isi nilainya')
            problems.append('Isi file .env')
        else:
            fail('.env dan .env.example tidak ada')
            problems.append('Buat file .env')
            return {}

    env = read_env()
    provider = env.get('VILULU_LLM_PROVIDER', '')
    ok(f'LLM provider: {provider or "kosong"}')
    if provider == 'gemini_web' and not env.get('VILULU_WMB_RELAY_TAB_TARGET'):
        warn('VILULU_WMB_RELAY_TAB_TARGET kosong, ini penyebab unknown route')
        problems.append('Isi VILULU_WMB_RELAY_TAB_TARGET atau ganti provider ke ollama')
    return env


# 6. WebMCP Bridge (tidak bisa dicek dari Python)
def check_webmcp():
    warn('WebMCP Bridge: pastikan extension terpasang dan aktif, dan tab target sudah diisi di hub')


def main():
    print('=== ViLulu setup ===')
    check_python()
    setup_venv()
    check_vbcable()
    env = check_env()
    check_ollama(env)
    check_webmcp()

    print()
    if problems:
        print('Masih perlu tindakan manual:')
        for p in problems:
            print(' - ' + p)
    else:
        print('Semua komponen siap.')
    input('Tekan Enter untuk keluar...')


if __name__ == '__main__':
    main()
