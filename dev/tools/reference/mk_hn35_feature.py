import json,struct,os
ROOT='/mnt/d/z9proj/nikon-fw'
eg=open(ROOT+'/port/af_models/Z_9_0532_final35.eg.bin','rb').read()
B=0x40160000
cave=open('/mnt/d/z9proj/tmp/hn35/hn35.bin','rb').read()
assert len(cave)<0x400
def bl(site,target):
    return 0x94000000 | (((target-site)>>2) & 0x03ffffff)
sites=[('0xE24218',0x40F84218,0x94005b27,0x409F8640,'K'),('0xE2437C',0x40F8437C,0x940011e0,0x409F8680,'F2'),('0xE24278',0x40F84278,0xd63f0100,0x409F870C,'Q1'),('0xE2428C',0x40F8428C,0xd63f0100,0x409F870C,'Q2')]
patches=[{'eg_offset':'0x898600','new':cave.hex(),'name':'HN35 cave 0x409F8600: keep_going/K/F2/Q'}]
for off,va,orig,tgt,name in sites:
    w=struct.unpack_from('<I',eg,int(off,16))[0]; assert w==orig,(name,hex(w))
    nw=bl(va,tgt); patches.append({'eg_offset':off,'new':struct.pack('<I',nw).hex(),'name':f'HN35 {name}: bl 0x{tgt:08x}'})
os.makedirs(ROOT+'/port/precap_hn35/features',exist_ok=True)
out=ROOT+'/port/precap_hn35/features/hn35_buffer_full.json'
json.dump({'name':'hn35_buffer_full','patch':patches},open(out,'w'),indent=2)
print('wrote',out,'patches',len(patches),'cave',len(cave))
for p in patches[1:]: print(p['eg_offset'],p['new'])