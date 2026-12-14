import pathlib
p = pathlib.Path('C:/AI/ViLulu/core/llm/gemini_web_client.py')
s = p.read_text(encoding='utf-8')
a = '+ chr(10) + chr(10) + VOWEL_HINT'
assert s.count(a) == 1, 'pemakaian VOWEL_HINT tidak ketemu'
s = s.replace(a, '')
k0 = s.index('VOWEL_HINT = (')
k1 = s.index(chr(10), k0) + 1
s = s[:k0] + s[k1:]
assert 'VOWEL_HINT' not in s, 'masih ada sisa VOWEL_HINT'
p.write_text(s, encoding='utf-8')
print('instruksi vokal dihapus')
