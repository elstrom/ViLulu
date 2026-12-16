import ast, pathlib

root = pathlib.Path('C:/AI/ViLulu')
skips = {
    '.git', '.venv', 'venv', 'node_modules', 'pycache', 'models', 'assets',
    '.gdrive', '.pytest_cache', 'backups', 'logs', 'tts_benchmark', 'audio_cache',
    'vector_store', 'laporan'
}
exts = {'.py', '.js', '.html', '.css', '.slint', '.bat', '.ps1', '.cmd', '.json', '.md', '.txt', '.yaml', '.toml'}

for p in sorted(root.rglob('*')):
    if not p.is_file():
        continue
    if set(p.parts) & skips:
        continue
    rel = p.relative_to(root).as_posix()
    if '.agents/skills/impeccable/reference' in rel or '.agents/skills/impeccable/scripts/data' in rel:
        continue
    if any(x in p.name for x in ['.bak', '.broken', '.sebelum_revert']):
        continue
    if p.suffix.lower() not in exts:
        continue
    info = []
    try:
        txt = p.read_text(encoding='utf-8', errors='ignore')
        if p.suffix == '.py':
            tree = ast.parse(txt)
            doc = ast.get_docstring(tree)
            if doc:
                info.append('DOC: ' + doc.splitlines()[0][:120])
            defs = [n.name for n in tree.body if isinstance(n, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))]
            if defs:
                info.append('DEFS: ' + ', '.join(defs[:15]))
        else:
            lines = [l.strip() for l in txt.splitlines()[:15] if l.strip()]
            info.append('HEAD: ' + ' | '.join(lines[:4])[:160])
    except Exception as e:
        info.append(f'ERR: {e}')
    print(f'{rel} || ' + ' ; '.join(info))
