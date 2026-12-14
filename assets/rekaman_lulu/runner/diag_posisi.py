import re, sys
sys.path.insert(0, 'C:/AI/ViLulu')
TXT = '[V:a]Ha[V:o]lo [V:u]se[V:a]mu[V:a]nya, [V:e]se[V:a]la[V:a]mat [V:a]da[V:a]ng [V:e]di [V:o]to[V:o]ko [V:u]kue [V:a]ka[V:i]mi.'
syms = re.findall(chr(91) + 'V:(\w)' + chr(93), TXT)
st = TXT
while chr(91) + 'V:' in st:
    i0 = st.index(chr(91) + 'V:')
    st = st[:i0] + st[i0 + 5:]
low = st.lower()
print('syms', len(syms), syms)
print('teks', repr(st))
pos = []
idx = 0
for s_ in syms:
    j = low.find(s_, idx)
    if j >= 0:
        pos.append((j, s_))
        idx = j + 1
    else:
        print('TIDAK KETEMU', s_, 'mulai', idx)
print('cocok', len(pos), 'dari', len(syms))
