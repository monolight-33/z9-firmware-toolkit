import json,struct,os
root='/mnt/d/z9proj/nikon-fw'
code=open('/mnt/d/z9proj/tmp/hn48/hn48_gate.bin','rb').read()
cave=0x409F8800; hook=0x410FFD98; base=0x40160000
assert len(code)==336 and cave-base==0x898800 and hook-base==0xF9FD98
bl=0x94000000 | (((cave-hook)//4) & 0x03FFFFFF)
feat={'name':'hn48_det60_gated','patch':[
 {'eg_offset':hex(cave-base),'new':code.hex(),'name':'hn48_gate stub (session gated)'},
 {'eg_offset':hex(hook-base),'new':struct.pack('<I',bl).hex(),'name':'hook selector call'}]}
os.makedirs(root+'/port/af_opt/features',exist_ok=True)
json.dump(feat,open(root+'/port/af_opt/features/hn48_det60_gated.json','w'))
print('code',len(code),'bl',hex(bl))