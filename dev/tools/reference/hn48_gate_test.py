#!/usr/bin/env python3
from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm64_const import (UC_ARM64_REG_X0, UC_ARM64_REG_SP, UC_ARM64_REG_X29, UC_ARM64_REG_X30, UC_ARM64_REG_PC, UC_ARM64_REG_X3, UC_ARM64_REG_X4)
from unicorn import arm64_const as c
import struct
CAVE=0x409F8800; SELECTOR=0x410FFAA0; SENT=0x50001000; CTX=0x123456789abcdef0; RT=0x0A0FFFD320
blob=open('/mnt/d/z9proj/tmp/hn48/hn48_gate.bin','rb').read()
assert len(blob)==336
MRS_CNT=[0x409f885c,0x409f88c4]; MRS_FRQ=[0x409f8860]
mu=Uc(UC_ARCH_ARM64,UC_MODE_ARM)
mu.mem_map(0x409F0000,0x20000); mu.mem_write(CAVE,blob)
mu.mem_map(0x410FF000,0x2000); mu.mem_write(SELECTOR,b'\xc0\x03\x5f\xd6') # ret
mu.mem_map(0x50000000,0x10000); mu.mem_write(SENT,b'\x00\x00\x20\xd4')
mu.mem_map(0x0A0FFFD000,0x1000)
cur={'st':0,'cnt':0,'frq':1000000,'selectors':0}
def on_code(uc,addr,size,user):
    if addr==SELECTOR:
        assert uc.reg_read(UC_ARM64_REG_X0)==CTX, 'x0 not forwarded'
        cur['selectors']+=1
        uc.reg_write(UC_ARM64_REG_X0,cur['st'])
    elif addr in MRS_CNT:
        uc.reg_write(UC_ARM64_REG_X3,cur['cnt']); uc.reg_write(UC_ARM64_REG_PC,addr+4)
    elif addr in MRS_FRQ:
        uc.reg_write(UC_ARM64_REG_X4,cur['frq']); uc.reg_write(UC_ARM64_REG_PC,addr+4)
mu.hook_add(UC_HOOK_CODE,on_code)
def run(st):
    cur['st']=st; cur['selectors']=0
    mu.reg_write(UC_ARM64_REG_X0,CTX)
    for r in range(19,29): mu.reg_write(getattr(c,f'UC_ARM64_REG_X{r}'),0x2000000000000000+r)
    mu.reg_write(UC_ARM64_REG_X29,0x2222222222222222); mu.reg_write(UC_ARM64_REG_X30,SENT); mu.reg_write(UC_ARM64_REG_SP,0x50008000)
    mu.emu_start(CAVE,SENT,0,1000)
    assert cur['selectors']==1, ('selector called',cur['selectors'])
    for r in range(19,29): assert mu.reg_read(getattr(c,f'UC_ARM64_REG_X{r}'))==0x2000000000000000+r, ('callee-saved',r)
    assert mu.reg_read(UC_ARM64_REG_SP)==0x50008000 and mu.reg_read(UC_ARM64_REG_X29)==0x2222222222222222 and mu.reg_read(UC_ARM64_REG_X30)==SENT
    return mu.reg_read(UC_ARM64_REG_X0)&0xffffffff
def rt():
    b=mu.mem_read(RT,32); return struct.unpack('<IIIIII', b[:24])
def set_rt(b): mu.mem_write(RT,bytes(b))
# 1 cold garbage magic -> clear, stock, return 0x209
mu.mem_write(RT, b'\xef\xbe\xad\xde' + b'\x01'*28)
cur['cnt']=10_000_000
assert run(0x209)==0x209; r=rt(); assert r[0]==0x38344e48 and r[1]==0, r
# 2 still inactive
cur['cnt']+=1000; assert run(0x209)==0x209
# 3 arm on 0x206 (first call stock, active set)
cur['cnt']+=1000; assert run(0x206)==0x206; r=rt(); assert r[1]==1, r
# 4 active swaps
cur['cnt']+=1000; assert run(0x206)==0x208
cur['cnt']+=1000; assert run(0x209)==0x20a
cur['cnt']+=1000; assert run(0x210)==0x211
cur['cnt']+=1000; assert run(0x21c)==0x219
cur['cnt']+=1000; assert run(0x218)==0x219
cur['cnt']+=1000; assert run(0x20b)==0x208
cur['cnt']+=1000; assert run(0x20c)==0x208
cur['cnt']+=1000; assert run(0x300)==0x300
# 8 timeout 2s
cur['cnt']+=2*cur['frq']+1; assert run(0x209)==0x209; assert rt()[1]==0
# 9 rearm on 0x207
cur['cnt']+=1000; assert run(0x207)==0x207; assert rt()[1]==1
cur['cnt']+=1000; assert run(0x207)==0x208
# 10 counter rollback
cur['cnt']-=5000; assert run(0x209)==0x209; assert rt()[1]==0
# 11 exact 2s boundary still fresh
cur['cnt']+=1000; assert run(0x206)==0x206; cur['cnt']+=2*cur['frq']; assert run(0x209)==0x20a; assert rt()[1]==1
# 12 stale + arm state returns stock but re-arms
cur['cnt']+=3*cur['frq']; assert run(0x206)==0x206; assert rt()[1]==1
cur['cnt']+=1000; assert run(0x206)==0x208
print('PASS: gated HN48 stub — cold inactive, arm on half-press states, swap table, 2s timeout, counter rollback, stale re-arm, ABI preserved')
print('RT fields magic/active/seen:', hex(rt()[0]), rt()[1], hex(struct.unpack('<Q',mu.mem_read(RT+8,8))[0]))