#!/usr/bin/env python3
"""Make an OPlus UFF fingerprint HAL announce finger-down and finger-up to the
framework, so a vivo (or other OEM) fingerprint UI can draw its FOD animation.

    usage: patch_fp_hal.py <path to vendor.oplus.hardware.biometrics.fingerprint@2.1-service_uff>
           patch_fp_hal.py --dry-run <path>      show what would change, write nothing

WHY
    vivo's UI learns that a finger touched the sensor from IVivoFingerprintExt,
    a binder extension on the AIDL fingerprint HAL.  The OPlus HAL does not
    implement it, so the UI never hears about the touch and never animates.

    The OPlus HAL does, however, have the framework callback in hand at exactly
    the two moments that matter.  It only logs there:

        onTouchDown():  ALOGI("onTouchDown() TimeStamp:%llu", ...)
        onTouchUp():    ALOGI("onTouchUp()")

    Each of those log statements is guarded by a runtime log-level test, so the
    whole guarded block is dead weight at normal log levels.  This script
    replaces each block with an inline call to the callback:

        onAcquired(AcquiredInfo::VENDOR, vendorCode)   VENDOR = 7

    The framework turns AcquiredInfo VENDOR + vendorCode N into help code
    1000 + N, so finger-down arrives as 1001 and finger-up as 1002 - which is
    what the vivo UI already listens for.

HOW IT STAYS PORTABLE
    Nothing here is a hard-coded file offset.  The two sites are found by their
    log format strings, and the call sequence is *learned from the binary being
    patched*: the script locates an onAcquired call the HAL already makes and
    copies that instruction shape, so the callback field offsets, the vtable
    slot and the stack scratch slot are always the ones this build uses.

    The patch is size-neutral - it only overwrites the guarded log block, and
    pads with NOPs.  Nothing moves, so no relocation or ELF surgery is needed.

SPDX-License-Identifier: Apache-2.0
"""
import struct, sys

DOWN_FMT = b'onTouchDown() TimeStamp:%llu'
UP_FMT   = b'onTouchUp()'
VENDOR   = 7          # AcquiredInfo::VENDOR
CODE_DOWN, CODE_UP = 1, 2      # -> framework help codes 1001 / 1002
NOP = 0xD503201F


# ---------------------------------------------------------------- ELF ------
class Elf:
    def __init__(self, blob):
        if blob[:4] != b'\x7fELF' or blob[4] != 2 or blob[5] != 1:
            raise SystemExit('not a 64-bit little-endian ELF')
        if struct.unpack_from('<H', blob, 18)[0] != 0xB7:
            raise SystemExit('not AArch64')
        self.b = blob
        phoff, = struct.unpack_from('<Q', blob, 32)
        phentsize, phnum = struct.unpack_from('<HH', blob, 54)
        self.loads = []
        for i in range(phnum):
            o = phoff + i * phentsize
            p_type, = struct.unpack_from('<I', blob, o)
            if p_type != 1:                      # PT_LOAD
                continue
            off, vaddr = struct.unpack_from('<QQ', blob, o + 8)
            filesz, = struct.unpack_from('<Q', blob, o + 32)
            flags, = struct.unpack_from('<I', blob, o + 4)
            self.loads.append((vaddr, off, filesz, flags))
        if not self.loads:
            raise SystemExit('no PT_LOAD segments')

    def va2off(self, va):
        for vaddr, off, filesz, _ in self.loads:
            if vaddr <= va < vaddr + filesz:
                return off + (va - vaddr)
        return None

    def off2va(self, off):
        for vaddr, o, filesz, _ in self.loads:
            if o <= off < o + filesz:
                return vaddr + (off - o)
        return None

    def exec_ranges(self):
        """(file_offset, size) of every executable PT_LOAD."""
        return [(o, sz) for _, o, sz, fl in self.loads if fl & 1]


# ------------------------------------------------------- A64 encode/decode --
def ldr_x(rt, rn, imm):          # ldr xRt, [xRn, #imm]
    assert imm % 8 == 0 and 0 <= imm // 8 < 4096, f'bad ldr offset {imm}'
    return 0xF9400000 | (imm // 8) << 10 | rn << 5 | rt

def sub_x_imm(rd, rn, imm):      # sub xRd, xRn, #imm
    assert 0 <= imm < 4096, f'bad sub imm {imm}'
    return 0xD1000000 | imm << 10 | rn << 5 | rd

def movz_w(rd, imm):             # mov wRd, #imm
    assert 0 <= imm < 65536
    return 0x52800000 | imm << 5 | rd

def cbz_x(rt, byte_delta):       # cbz xRt, .+delta
    assert byte_delta % 4 == 0
    imm19 = (byte_delta // 4) & 0x7FFFF
    return 0xB4000000 | imm19 << 5 | rt

def blr(rn):
    return 0xD63F0000 | rn << 5


def d_ldr_x(w):
    """decode `ldr xRt,[xRn,#imm]` -> (rt, rn, imm) or None"""
    if (w & 0xFFC00000) != 0xF9400000:
        return None
    return (w & 31, (w >> 5) & 31, ((w >> 10) & 0xFFF) * 8)

def d_sub_x_imm(w):
    if (w & 0xFFC00000) != 0xD1000000:
        return None
    return (w & 31, (w >> 5) & 31, (w >> 10) & 0xFFF)

def d_adrp(w):
    """decode adrp xRd, page -> (rd, page_delta) or None"""
    if (w & 0x9F000000) != 0x90000000:
        return None
    immlo = (w >> 29) & 3
    immhi = (w >> 5) & 0x7FFFF
    imm = (immhi << 2) | immlo
    if imm & (1 << 20):
        imm -= 1 << 21
    return ((w & 31), imm << 12)

def d_add_x_imm(w):
    if (w & 0xFFC00000) != 0x91000000:
        return None
    return (w & 31, (w >> 5) & 31, (w >> 10) & 0xFFF)

def d_cmp_w_imm(w):
    """cmp wRn, #imm  (subs wzr, wRn, #imm)"""
    if (w & 0xFFC0001F) != 0x7100001F:
        return None
    return ((w >> 5) & 31, (w >> 10) & 0xFFF)

def d_bcond(w):
    if (w & 0xFF000010) != 0x54000000:
        return None
    imm19 = (w >> 5) & 0x7FFFF
    if imm19 & (1 << 18):
        imm19 -= 1 << 19
    return (w & 15, imm19 * 4)          # (cond, byte delta)

def is_bl(w):
    return (w & 0xFC000000) == 0x94000000


# --------------------------------------------------------------- helpers ---
def find_cstring(elf, needle):
    """file offset of a NUL-terminated string equal to `needle`."""
    hits = []
    start = 0
    while True:
        i = elf.b.find(needle + b'\0', start)
        if i < 0:
            break
        if i == 0 or elf.b[i - 1] == 0:          # a real string start
            hits.append(i)
        start = i + 1
    if len(hits) != 1:
        raise SystemExit(f'expected exactly one {needle!r} in the binary, found {len(hits)}')
    return hits[0]


def find_adrp_add_to(elf, target_va, reg):
    """Every `adrp xReg,page / add xReg,xReg,#lo12` pair resolving to target_va."""
    out = []
    for base, size in elf.exec_ranges():
        for off in range(base, base + size - 8, 4):
            w = struct.unpack_from('<I', elf.b, off)[0]
            a = d_adrp(w)
            if not a or a[0] != reg:
                continue
            va = elf.off2va(off)
            if va is None:
                continue
            page = (va & ~0xFFF) + a[1]
            # the add usually follows immediately, but tolerate a small gap
            for k in range(1, 5):
                w2 = struct.unpack_from('<I', elf.b, off + 4 * k)[0]
                ad = d_add_x_imm(w2)
                if ad and ad[0] == reg and ad[1] == reg:
                    if page + ad[2] == target_va:
                        out.append(off)
                    break
    return out


def learn_template(elf):
    """Find an onAcquired call the HAL already makes and copy its shape.

    Looks for:  ldr xA,[x28,#F1] ; ldr x0,[xA,#F2] ; ... ldr x9,[x8,#0x40] ...
                sub x8,x29,#S ; blr x9
    and returns (F1, F2, S).  Slot 0x40 is onAcquired in the AIDL callback
    vtable; the same shape with a different slot is a different callback.
    """
    cands = {}
    for base, size in elf.exec_ranges():
        for off in range(base, base + size - 40, 4):
            w0 = struct.unpack_from('<I', elf.b, off)[0]
            a = d_ldr_x(w0)
            if not a or a[1] != 28:                     # ldr xA,[x28,#F1]
                continue
            ra, _, f1 = a
            b = d_ldr_x(struct.unpack_from('<I', elf.b, off + 4)[0])
            if not b or b[0] != 0 or b[1] != ra:        # ldr x0,[xA,#F2]
                continue
            f2 = b[2]
            slot = sret = None
            for k in range(2, 10):
                w = struct.unpack_from('<I', elf.b, off + 4 * k)[0]
                c = d_ldr_x(w)
                if c and c[0] == 9 and c[1] == 8:
                    slot = c[2]
                s = d_sub_x_imm(w)
                if s and s[0] == 8 and s[1] == 29:
                    sret = s[2]
                if w == blr(9):
                    break
            if slot == 0x40 and sret is not None:
                cands[(f1, f2, sret)] = cands.get((f1, f2, sret), 0) + 1
    if not cands:
        raise SystemExit(
            'could not find an existing onAcquired call to copy the calling\n'
            '  convention from.  This HAL is too different - patch it by hand.')
    best = max(cands.items(), key=lambda kv: kv[1])[0]
    return best


def find_log_block(elf, fmt_off):
    """Locate the guarded ALOGI block that prints the string at fmt_off.

    Returns (guard_off, cmp_off, skip_off) - the block to overwrite is
    [guard_off, skip_off), and everything strictly between guard_off and
    cmp_off is unrelated scheduling that must be kept.
    """
    fmt_va = elf.off2va(fmt_off)
    sites = find_adrp_add_to(elf, fmt_va, 2)          # x2 = the format string
    if len(sites) != 1:
        raise SystemExit(f'expected one ALOGI site for that string, found {len(sites)}')
    adrp_off = sites[0]

    # walk back to `cmp wN,#2` then the `ldr wN,[..]` that feeds it
    cmp_off = None
    for back in range(4, 40, 4):
        w = struct.unpack_from('<I', elf.b, adrp_off - back)[0]
        c = d_cmp_w_imm(w)
        if c:
            cmp_off = adrp_off - back
            cmp_reg = c[0]
            break
    if cmp_off is None:
        raise SystemExit('no log-level compare found before the ALOGI')

    bc = d_bcond(struct.unpack_from('<I', elf.b, cmp_off + 4)[0])
    if not bc:
        raise SystemExit('no conditional branch after the log-level compare')
    skip_off = cmp_off + 4 + bc[1]

    guard_off = None
    for back in range(4, 40, 4):
        w = struct.unpack_from('<I', elf.b, cmp_off - back)[0]
        if (w & 0xFFC00000) == 0xB9400000 and (w & 31) == cmp_reg:   # ldr wN,[..]
            guard_off = cmp_off - back
            break
    if guard_off is None:
        raise SystemExit('no log-level load found before the compare')

    # sanity: the dropped range must look like a logging call and nothing else
    bls = [o for o in range(cmp_off, skip_off, 4)
           if is_bl(struct.unpack_from('<I', elf.b, o)[0])]
    if len(bls) != 1:
        raise SystemExit(f'expected exactly one bl in the log block, found {len(bls)}')
    return guard_off, cmp_off, skip_off


def build_block(f1, f2, sret, vendor_code, skip_delta_from_cbz):
    return [
        ldr_x(8, 28, f1),                    # ldr x8, [x28, #f1]
        ldr_x(0, 8, f2),                     # ldr x0, [x8, #f2]   -> callback
        cbz_x(0, skip_delta_from_cbz),       # cbz x0, skip
        movz_w(1, VENDOR),                   # mov w1, #7
        movz_w(2, vendor_code),              # mov w2, #code
        ldr_x(8, 0, 0),                      # ldr x8, [x0]        -> vtable
        ldr_x(9, 8, 0x40),                   # ldr x9, [x8, #0x40] -> onAcquired
        sub_x_imm(8, 29, sret),              # sub x8, x29, #sret  -> sret slot
        blr(9),
    ]


def patch_site(elf, buf, fmt, code, tmpl, label, dry):
    f1, f2, sret = tmpl
    fmt_off = find_cstring(elf, fmt)
    guard, cmp_off, skip = find_log_block(elf, fmt_off)

    keep = [struct.unpack_from('<I', elf.b, o)[0] for o in range(guard + 4, cmp_off, 4)]
    room = (skip - guard) // 4
    need = 9 + len(keep)
    if room < need:
        raise SystemExit(f'{label}: log block is {room} instructions, need {need}')

    pad = room - need
    # layout: [nop padding][preserved][9-instruction call], call ends at skip
    words = [NOP] * pad + keep
    call_at = guard + 4 * len(words)
    cbz_pos = call_at + 8
    words += build_block(f1, f2, sret, code, skip - cbz_pos)

    va = elf.off2va(guard)
    print(f'  {label}:')
    print(f'    log block   : {va:#x} .. {elf.off2va(skip):#x}  ({room} instructions)')
    print(f'    preserved   : {len(keep)}   nop padding: {pad}')
    print(f'    emitting    : onAcquired(VENDOR={VENDOR}, vendorCode={code})'
          f'  -> framework help code {1000 + code}')
    if not dry:
        for i, w in enumerate(words):
            struct.pack_into('<I', buf, guard + 4 * i, w)


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('-')]
    dry = '--dry-run' in sys.argv or '-n' in sys.argv
    if len(args) != 1:
        raise SystemExit(__doc__)
    path = args[0]
    blob = open(path, 'rb').read()
    elf = Elf(blob)
    buf = bytearray(blob)

    tmpl = learn_template(elf)
    print(f'  learned the callback shape from this binary:')
    print(f'    callback holder : [x28, {tmpl[0]:#x}] -> [+{tmpl[1]:#x}]')
    print(f'    onAcquired slot : vtable +0x40')
    print(f'    status scratch  : [x29, -{tmpl[2]:#x}]')

    patch_site(elf, buf, DOWN_FMT, CODE_DOWN, tmpl, 'finger DOWN', dry)
    patch_site(elf, buf, UP_FMT,   CODE_UP,   tmpl, 'finger UP',   dry)

    if dry:
        print('  --dry-run: nothing written')
        return
    if bytes(buf) == blob:
        raise SystemExit('nothing changed - already patched?')
    assert len(buf) == len(blob)
    open(path, 'wb').write(buf)
    print(f'  written: {path} ({len(buf)} bytes, unchanged size)')


if __name__ == '__main__':
    main()
