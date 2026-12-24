
# -*- coding: utf-8 -*-
import sys, json, struct
sys.path.insert(0,'.')
import z9strings as zs
eg=open('_eg531.bin','rb').read()
BASE=0x40160000
FINE=0x1E301C0; BASIC=0x1E303B8
NEW_H=2760
def ceil1M(x): return ((int(x)+999999)//1000000)*1000000
patches=[]
for seg,base in (("Fine",FINE),("Basic",BASIC)):
    for i in range(5,12):
        off=base+i*24
        w,h,num,den,res,bps=struct.unpack_from('<HHIIIQ',eg,off)
        assert (w,h)==(4140,2330)
        nb=ceil1M(bps*NEW_H/2330)
        ho=off+2; bo=off+0x10
        patches.append({"name":"%s group-1 row %02d: height 2330->2760"%(seg,i),
            "eg_offset":"0x%X"%ho,"old":eg[ho:ho+2].hex(),
            "new":struct.pack('<H',NEW_H).hex(),
            "va":"0x%X"%(BASE+ho),
            "why":"N-RAW 4.1K 3:2 record geometry: height 2330->2760 (2752 effective +8 alignment). Width stays 4140 (4128+12). num/den/res untouched so the resolver still picks this row (row choice depends only on size class + rate)."})
        patches.append({"name":"%s group-1 row %02d: bps %d->%d"%(seg,i,bps,nb),
            "eg_offset":"0x%X"%bo,"old":eg[bo:bo+8].hex(),
            "new":struct.pack('<Q',nb).hex(),
            "va":"0x%X"%(BASE+bo),
            "why":"bits/px preserved: bps * 2760/2330 rounded up to whole Mbps (same rule as opengate_3254)"})
s=zs.Z9Strings(eg)
D322="322".encode('utf-16-le'); D752="752".encode('utf-16-le')
for sid in range(2097,2104):
    for L in range(zs.N_LANG):
        a=s.blobs[L]-BASE+s.t[L][sid]; b=s.blobs[L]-BASE+s.t[L][sid+1]
        slot=eg[a:b]; assert slot.count(D322)==1
        goff=a+slot.find(D322)
        patches.append({"name":"frame-size label id %d lang %d: 2322->2752"%(sid,L),
            "eg_offset":"0x%X"%goff,"old":eg[goff:goff+6].hex(),
            "new":D752.hex(),
            "va":"0x%X"%(BASE+goff),
            "why":"'[FX] 4128x2322; ...' -> '[FX] 4128x2752; ...' for the seven 4.1K N-RAW rows. In-place, identical UTF-16 length, no pool table/offset moves. Census: ids 2097..2103 are referenced only by P80 rows 56-62 and 70-74 (all N-RAW 4.1K, both quality tiers)."})
doc={"name":"nraw41k32",
 "note":("N-RAW 4.1K 3:2 (4128x2752 effective = 4140x2760 aligned) for Z9 5.31 -> 5.32. "
   "Route A (in-place): the Fine and Basic record tables each hold a 7-row 4140x2330 group (idx 5..11 = 120/100/60/50/30/25/24p) which is record-size class 1 in resolver 0x40D208A4 (rate+5 / rate+26), so h+bps of those rows can be changed with no indexer change, no new row, no menu row, no new string id. "
   "Pairs with opengate_3254 (same trick for the 8.3K group idx 2..4); no byte overlap (0x1E301F0..0x1E30220 / 0x1E303E8..0x1E30418 vs ours 0x1E30238..0x1E302C8 / 0x1E30430..0x1E304C0). "
   "Labels: the 7 stock '[FX] 4128x2322' strings (ids 2097..2103, 29 languages) are rewritten in place to 4128x2752 (same UTF-16 length) instead of appending ids 3302+, because the pool chain already runs to 3239 and any new id forces the whole table set to be relocated."),
 "uses_ids":{},
 "patch":patches}
json.dump(doc, open('nraw41k32/features/nraw41k32.json','w',encoding='utf-8'), indent=1, ensure_ascii=False)
print("wrote", len(patches), "patches ->", 'nraw41k32/features/nraw41k32.json')
