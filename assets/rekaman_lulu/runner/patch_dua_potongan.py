import pathlib
NL = chr(10)
p = pathlib.Path('C:/AI/ViLulu/core/llm/gemini_web_client.py')
s = p.read_text(encoding='utf-8')
old = '    for part in parts:' + NL + '        for chunk in _split_speech(part):' + NL + '            pieces.append((' + chr(39) + ' ' + chr(39) + ' + chunk) if emitted else chunk)' + NL + '            emitted = True'
assert s.count(old) == 1, 'loop tidak ketemu'
new_loop = NL.join([
    '    for part in parts:',
    '        first, rest = _first_and_rest(part)',
    '        for chunk in [c for c in (first, rest) if c]:',
    "            pieces.append((' ' + chunk) if emitted else chunk)",
    '            emitted = True',
])
new_fn = NL.join([
    'def _first_and_rest(text: str) -> tuple[str, str]:',
    '    for idx, ch in enumerate(text):',
    "        if ch in '.!?' and idx + 1 < len(text) and text[idx + 1] == ' ':",
    '            return text[: idx + 1], text[idx + 2 :]',
    "    return text, ''",
    '',
    '',
])
s = s.replace(old, new_loop)
anchor = 'def _speech_pieces('
assert s.count(anchor) == 1, 'anchor fungsi tidak ketemu'
s = s.replace(anchor, new_fn + anchor)
p.write_text(s, encoding='utf-8')
print('dua potongan ok')
