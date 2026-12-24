
# -*- coding: utf-8 -*-
import sys, json, struct
sys.path.insert(0,'.')
import z9strings as zs
eg=bytearray(open('_eg531.bin','rb').read())
orig=bytes(eg)
d=json.load(open('nraw41k32/features/nraw41k32.json',encoding='utf-8'))
changed=set()
for p in d['patch']:
    off=int(p['eg_offset'],16); old=bytes.fromhex(p['old']); new=bytes.fromhex(p['new'])
    assert bytes(eg[off:off+len(old)])==old, ("old mismatch", p['name'], hex(off), eg[off:off+len(old)].hex())
    eg[off:off+len(new)]=new
    changed.update(range(off,off+len(new)))
diff=[i for i in range(len(eg)) if eg[i]!=orig[i]]
print("declared bytes", len(changed), "actual changed", len(diff), "undeclared", len(set(diff)-changed))
# read back rows
for seg,base in (("Fine",0x1E301C0),("Basic",0x1E303B8)):
    for i in range(5,12):
        w,h,num,den,res,bps=struct.unpack_from('<HHIIIQ',eg,base+i*24)
        print(seg,i,w,h,"%d/%d"%(num,den),res,bps)
s=zs.Z9Strings(bytes(eg))
bad=0
for sid in range(2097,2104):
    for L in range(zs.N_LANG):
        t=s.get(sid,L)
        if "2752" not in t or "2322" in t: bad+=1; print("BAD",sid,L,t)
print("labels ok" if bad==0 else "labels BAD %d"%bad)
print(repr(s.get(2097,1)), "|", repr(s.get(2103,1)), "|", repr(s.get(2100,10)), "|", repr(s.get(2100,6)))
