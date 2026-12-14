import pathlib
NL = chr(10)
p = pathlib.Path('C:/AI/ViLulu/core/llm/gemini_web_client.py')
s = p.read_text(encoding='utf-8')
a = s.index('def _speech_pieces(')
b = s.index('def _sql_lit(')
new = NL.join([
"def _speech_pieces(parts: list[str], emitted: bool) -> list[str]:",
"    pieces: list[str] = []",
"    for part in parts:",
"        chunks = _split_speech(part)",
"        if not chunks:",
"            continue",
"        first = chunks[0]",
"        rest = ' '.join(chunks[1:]).strip()",
"        for piece in ([first, rest] if rest else [first]):",
"            pieces.append((' ' + piece) if emitted else piece)",
"            emitted = True",
"    return pieces",
"",
"",
"",
])
s = s[:a] + new + s[b:]
p.write_text(s, encoding='utf-8')
print('speech_pieces diubah')
