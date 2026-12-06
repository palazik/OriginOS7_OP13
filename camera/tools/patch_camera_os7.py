#!/usr/bin/env python3
"""OS6 camera fix set (rounds 14/22/29/33/34/42), re-mapped to the OriginOS 7 binaries.

All edits are in place, same size, and each site is verified against its expected original
instruction before writing.
  registVivoDevice / getVivoCameraProvider / registVivoVif:
      bl AServiceManager_getService -> bl AServiceManager_checkService (no 5 s block per call)
      retry counters -> 0 (loop exits through its own give-up path)
  shouldSkipProvider: body -> `mov w0,#0; ret` (vivo hides provider vendor_qti/0)
  UBSan traps on stream-config latency (endConfigureLocked, reconfigureCamera) -> nop
"""
import struct, sys, os, shutil
ROOT = __import__('os').environ.get('TREE', '.') + '/system/system'
BAK = __import__('os').environ.get('BACKUP_DIR', 'backup_camera')
NOP, RET, MOVW0_0, MOVW24_0 = 0xd503201f, 0xd65f03c0, 0x52800000, 0x52800018
def bl(pc, tgt): return 0x94000000 | (((tgt - pc) >> 2) & 0x3ffffff)
def isbl(v, pc, tgt): return v == bl(pc, tgt)
def iscond(v, cond): return (v & 0xff000010) == 0x54000000 and (v & 0xf) == cond   # b.<cond>
VS, NE = 6, 1

FILES = {
 "bin/cameraserver": dict(get=0x523388, chk=0x521330,
     getsites=[0x407240, 0x407380, 0x306e74], counters=[(0x40732c, 0x52800c98)],
     skip=0x237100, ubsan=[(0x2ccfc4, VS), (0x2ccfcc, NE), (0x33821c, VS), (0x338240, NE)]),
 "lib64/libcameraservice.so": dict(get=0x54d0d8, chk=0x547750,
     getsites=[0x42abe8, 0x42ad28, 0x326dfc], counters=[(0x42acd4, 0x52800c98)],
     skip=0x25ae9c, ubsan=[(0x2e8f90, VS), (0x2e8f98, NE), (0x358134, VS), (0x358158, NE)]),
 "lib64/libvivocameraservice.so": dict(get=0xbef18, chk=0xc0478,
     getsites=[0x85cbc, 0x85f44], counters=[(0x85f00, 0x52800338)], skip=None, ubsan=[]),
}

def off(d, va):
    ph = struct.unpack_from('<Q', d, 0x20)[0]; n = struct.unpack_from('<H', d, 0x38)[0]
    for i in range(n):
        t, f, o, v, pa, fs, ms = struct.unpack_from('<IIQQQQQ', d, ph + i*56)
        if t == 1 and (f & 1) and v <= va < v + fs: return va - v + o
    raise SystemExit("vaddr %x not in an executable segment" % va)

os.makedirs(BAK, exist_ok=True)
for rel, c in FILES.items():
    p = os.path.join(ROOT, rel); d = bytearray(open(p, 'rb').read())
    rd = lambda va: struct.unpack_from('<I', d, off(d, va))[0]
    def wr(va, v): struct.pack_into('<I', d, off(d, va), v)
    edits = []
    for a in c["getsites"]:
        v = rd(a)
        if isbl(v, a, c["chk"]): print("  already", rel, hex(a)); continue
        assert isbl(v, a, c["get"]), "%s %x: not bl getService (%08x)" % (rel, a, v)
        edits.append((a, bl(a, c["chk"])))
    for a, orig in c["counters"]:
        v = rd(a)
        if v == MOVW24_0: continue
        assert v == orig, "%s %x: counter %08x != %08x" % (rel, a, v, orig)
        edits.append((a, MOVW24_0))
    if c["skip"]:
        a = c["skip"]
        if rd(a) != MOVW0_0:
            assert rd(a) == 0xd503233f, "%s %x: not paciasp" % (rel, a)          # paciasp
            assert (rd(a+4) & 0xffc003ff) == 0xa98003fd, "%s %x: not stp x29,x30,[sp,#-N]!" % (rel, a+4)
            edits += [(a, MOVW0_0), (a+4, RET)]
    for a, cond in c["ubsan"]:
        v = rd(a)
        if v == NOP: continue
        assert iscond(v, cond), "%s %x: expected b.cond %d, got %08x" % (rel, a, cond, v)
        edits.append((a, NOP))
    if not edits: print("[=]", rel, "already fully patched"); continue
    b = os.path.join(BAK, os.path.basename(rel) + ".orig")
    if not os.path.exists(b): shutil.copy2(p, b)
    for a, v in edits: wr(a, v)
    open(p, 'wb').write(d)
    print("[+] %s: %d instructions patched" % (rel, len(edits)))
