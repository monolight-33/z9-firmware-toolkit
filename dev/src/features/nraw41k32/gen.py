
# -*- coding: utf-8 -*-
import sys, json, struct, os
sys.path.insert(0,'.')
import z9strings as zs
EG='_eg531.bin'
eg=open(EG,'rb').read()
BASE=0x40160000
FINE=0x1E301C0; BASIC=0x1E303B8
OLD_H=2330; NEW_H=2760
def ceil1M(x):
    return ((int(x)+999999)//1000000)*1000000
patches=[]
meta=[]
rows=[]
for seg,base in (("Fine",FINE),("Basic",BASIC)):
    for i in range(5,12):
        off=base+i*24
        w,h,num,den,res,bps=struct.unpack_from('<HHIIIQ',eg,off)
        assert (w,h)==(4140,2330), (seg,i,w,h)
        nb=ceil1M(bps*NEW_H/OLD_H)
        rows.append((seg,i,off,w,h,num,den,bps,nb))
        ho=off+2; bo=off+0x10
        patches.append({"name":"%s r%02d height 2330->2760"%(seg,i),
            "eg_offset":"0x%X"%ho,"old":eg[ho:ho+2].hex(),
            "new":struct.pack('<H',NEW_H).hex(),
            "va":"0x%X"%(BASE+ho),
            "why":"N-RAW 4.1K 3:2: record geometry height 2330 -> 2760 (= 2752 effective +8 alignment), same group row; width stays 4140"})
        patches.append({"name":"%s r%02d bps %d -> %d"%(seg,i,bps,nb),
            "eg_offset":"0x%X"%bo,"old":eg[bo:bo+8].hex(),
            "new":struct.pack('<Q',nb).hex(),
            "va":"0x%X"%(BASE+bo),
            "why":"bits/px preserved: bps * 2760/2330, rounded up to whole Mbps (same rule as opengate_3254)"})
for r in rows: print(r[0], "r%02d"%r[1], hex(r[2]), r[3],"x",r[4], "%d/%d"%(r[5],r[6]), r[7], "->", r[8])
# ---- text patches
s=zs.Z9Strings(eg)
D322="322".encode('utf-16-le'); D752="752".encode('utf-16-le')
texts=[]
for sid in range(2097,2104):
    for L in range(zs.N_LANG):
        a=s.blobs[L]-BASE+s.t[L][sid]; b=s.blobs[L]-BASE+s.t[L][sid+1]
        slot=eg[a:b]
        n=slot.count(D322)
        assert n==1, (sid,L,n,slot)
        k=slot.find(D322)
        assert k>=0
        goff=a+k
        texts.append((sid,L,goff,slot))
        patches.append({"name":"label id %d lang %d: 322 -> 752"%(sid,L),
            "eg_offset":"0x%X"%goff,"old":eg[goff:goff+6].hex(),
            "new":D752.hex(),
            "va":"0x%X"%(BASE+goff),
            "why":"frame-size page 4.1K N-RAW label '[FX] 4128x2322' -> '4128x2752' (in-place, same UTF-16 length; ids 2097..2103 are referenced only by P80 rows 56-62/70-74)"})
print("text patches", len(texts), "ids 2097..2103, all langs have exactly one '322' -> '752'")
print("total patches", len(patches))
json.dump(patches, open('nraw41k32/_patches_dump.json','w'), indent=1)
