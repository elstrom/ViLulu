import pathlib
NL = chr(10)
p = pathlib.Path('C:/AI/ViLulu/core/engine/orchestrator.py')
s = p.read_text(encoding='utf-8')
a1 = 'from core.avatar.expression_tags import ExprCue, ExpressionTagStream, ParamCue, SessionChatCue, split_stream'
assert s.count(a1) == 1
s = s.replace(a1, a1.replace('SessionChatCue, split_stream', 'SessionChatCue, VowelCue, split_stream'))
a2 = 'if isinstance(clause, (ExprCue, ParamCue)):'
assert s.count(a2) == 1
s = s.replace(a2, 'if isinstance(clause, VowelCue):' + NL + ' ' * 20 + 'continue' + NL + ' ' * 16 + a2)
p.write_text(s, encoding='utf-8')
print('consumer patched')
