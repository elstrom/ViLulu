import pathlib
p = pathlib.Path('C:/AI/ViLulu/core/llm/gemini_web_client.py')
s = p.read_text(encoding='utf-8')
hint = "VOWEL_HINT = ('[ARTIKULASI MULUT] Di dalam <speak>, tulis tag [V:a] [V:i] [V:u] [V:e] [V:o] untuk vokal, dan [V:m] [V:b] [V:p] [V:f] [V:v] untuk bunyi bibir, tepat sebelum suku kata yang mengucapkannya. Bunyi lain tidak perlu tag. Tag tidak boleh diucapkan.')"
assert s.count('+ TOOL_HINT') == 1
s = s.replace('+ TOOL_HINT', '+ TOOL_HINT + chr(10) + chr(10) + VOWEL_HINT')
anchor = 'MAX_GUIDE_ROUNDS = 5'
assert s.count(anchor) == 1
s = s.replace(anchor, hint + chr(10) + anchor)
p.write_text(s, encoding='utf-8')
print('patched')
