import pathlib
p = pathlib.Path('C:/AI/ViLulu/core/engine/orchestrator.py')
s = p.read_text(encoding='utf-8')
old = 'if first_stream_task is None:'
new = 'if first_stream_task is None and not clause_phones.get(final_text):'
assert s.count(old) == 1, 'anchor tidak unik'
s = s.replace(old, new)
p.write_text(s, encoding='utf-8')
print('klausa1 patched')
