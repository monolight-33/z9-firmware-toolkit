import struct
from unicorn import *
from unicorn.arm64_const import *

STUB_VA   = 0x408CF7C0      # link address in link4.ld = 0x40160000 + 0x76F7C0
BL_OFF    = 0x408CF938 - STUB_VA
COMMIT_LOCAL = 0x42000000
GATE1, GATE2, DB, DBCNT = 0xA03F493C4, 0xA03F5206C, 0xA02950198, 0xA02AB217C
TAB, STACK, FREE = 0x200000, 0x400000, 0x8F00000000

stub = bytearray(open('/mnt/d/z9proj/fixb/stubb3.bin','rb').read())
rel = (COMMIT_LOCAL - (STUB_VA + BL_OFF)) >> 2
struct.pack_into('<I', stub, BL_OFF, 0x94000000 | (rel & 0x3FFFFFF))

mu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
def m(a, sz): mu.mem_map(a & ~0xfff, ((sz + 0xfff) & ~0xfff) + 0x1000, UC_PROT_ALL)
def w32(a, v): mu.mem_write(a, struct.pack('<I', v))
def r32(a): return struct.unpack('<I', mu.mem_read(a, 4))[0]
m(STUB_VA, 0x2000); m(COMMIT_LOCAL, 0x2000); m(TAB, 0x20000); m(STACK, 0x10000)
m(0xA02000000, 0x80000000); m(FREE, 0x2000)
mu.mem_write(COMMIT_LOCAL, open('/mnt/d/z9proj/fixb/commit.bin','rb').read())

def mkrec(addr, rid, status):
    w32(addr, rid); w32(addr + 4, status); return addr
R = dict(q604=mkrec(0x210000,0x06000604,1), q605=mkrec(0x210010,0x06000605,1),
         q606=mkrec(0x210020,0x06000606,1), f6f10=mkrec(0x210030,0x04006F10,0),
         q604b=mkrec(0x210040,0x06000604,1))

def run(name, g1=1, g2=3, a168=0, statuses=None, dbval=5, count=4):
    st = dict(q604=1,q605=1,q606=1,f6f10=0,q604b=1)
    if statuses: st.update(statuses)
    mu.mem_write(STUB_VA, bytes(stub))
    mu.mem_write(FREE, b'\x00' * 16)
    w32(GATE1, g1); w32(GATE2, g2); w32(GATE2+0x1a8, a168)
    w32(DBCNT, 1); w32(DB, 0x06000604); w32(DB+0x20, dbval)
    for k,a in (('q604',R['q604']),('q605',R['q605']),('q606',R['q606']),('f6f10',R['f6f10']),('q604b',R['q604b'])):
        w32(a+4, st[k])
    tbl = [R['q604'], R['f6f10'], R['q605'], R['q606']] if name!='dupid' else [R['q604'], R['q604b']]
    for i,r in enumerate(tbl): mu.mem_write(TAB+i*8, struct.pack('<Q', r))
    SP0 = STACK + 0x6000
    mu.reg_write(UC_ARM64_REG_SP, SP0); mu.reg_write(UC_ARM64_REG_X0, TAB)
    mu.reg_write(UC_ARM64_REG_X1, len(tbl)); mu.reg_write(UC_ARM64_REG_LR, 0xFFFFFFF0)
    try: mu.emu_start(STUB_VA, 0xFFFFFFF0, count=200000)
    except UcError: pass
    print('%-18s 604=%X 605=%X 606=%X 6F10=%X calls=%d db@commit=%d db@exit=%d sp_ok=%s w0=%X'
          % (name, r32(R['q604']+4), r32(R['q605']+4), r32(R['q606']+4), r32(R['f6f10']+4),
             r32(FREE), r32(FREE+4), r32(DB+0x20), hex(mu.reg_read(UC_ARM64_REG_SP))==hex(SP0),
             mu.reg_read(UC_ARM64_REG_X0)))

run('normal')
run('gate1=0', g1=0)
run('gate2=5(off)', g2=5)
run('gate2=6(on)', g2=6)
run('snapshot!=0', a168=1)
run('already_flipped', statuses=dict(q604=0,q605=0,q606=0,f6f10=1))
run('db_empty', dbval=0)