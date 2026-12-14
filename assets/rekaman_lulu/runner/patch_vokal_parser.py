import pathlib
Q = chr(34)
NL = chr(10)
p = pathlib.Path('C:/AI/ViLulu/core/avatar/expression_tags.py')
s = p.read_text(encoding='utf-8')
vs = 'VOWEL_SYMS = (' + ', '.join(Q + x + Q for x in ['a', 'i', 'u', 'e', 'o', 'm', 'b', 'p', 'f', 'v']) + ')'
cls = NL.join([vs, '', '', '@dataclass(frozen=True)', 'class VowelCue:', '    sym: str', '', '', 'StreamItem = Union[str, ExprCue, ParamCue, SessionChatCue, VowelCue]'])
a1 = 'StreamItem = Union[str, ExprCue, ParamCue, SessionChatCue]'
assert s.count(a1) == 1
s = s.replace(a1, cls)
a2 = '    if kind == ' + Q + 'SESSION_CHAT' + Q + ':'
assert s.count(a2) == 1
vb = NL.join(['    if kind == ' + Q + 'V' + Q + ':', '        sym = body.strip().lower()', '        return VowelCue(sym) if sym in VOWEL_SYMS else None'])
s = s.replace(a2, vb + NL + a2)
a3 = Q + 'SESSION_CHAT' + Q + '):'
assert s.count(a3) == 1
s = s.replace(a3, Q + 'SESSION_CHAT' + Q + ', ' + Q + 'V' + Q + '):')
p.write_text(s, encoding='utf-8')
print('patched')
