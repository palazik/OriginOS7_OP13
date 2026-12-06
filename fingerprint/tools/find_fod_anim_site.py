#!/usr/bin/env python3
"""Find, in YOUR build of FingerprintUI.apk, the one method that has to be
edited so the FOD animation plays, and print the exact smali to paste in.

    usage: find_fod_anim_site.py <path to FingerprintUI.apk>

WHY A FINDER INSTEAD OF A PATCH
    FingerprintUI.apk is obfuscated, and the obfuscated names differ between
    builds - the class called `a1/c` in one ROM is something else in the next.
    So this script does not look for names.  It looks for shapes that vivo's
    own protocol pins down and cannot rename:

      * the acquired-code dispatcher is the ONLY class in the apk whose code
        contains all three vivo vendor acquired codes 1011 / 1025 / 1040
        (0x3f3 / 0x401 / 0x410), and it holds a reference to KeyguardService;
      * KeyguardService itself is declared in AndroidManifest.xml, so its name
        is never obfuscated;
      * its FOD touch dispatcher is the method that logs
        "intercept touch event(action: %d, %d, %d)".

    Everything else is derived from those.

WHAT THE EDIT DOES
    The HAL patch (patch_fp_hal.py) makes finger-down arrive as acquired help
    code 1001 and finger-up as 1002.  Stock FingerprintUI ignores both, because
    on a vivo device the touch arrives over IVivoFingerprintExt instead.  The
    inserted code turns those two help codes back into the touch-down and
    touch-up events the UI already knows how to animate.

SPDX-License-Identifier: Apache-2.0
"""
import struct, sys, zipfile

VENDOR_CODES = (0x3f3, 0x401, 0x410)      # 1011 / 1025 / 1040
KGSVC = b'Lcom/vivo/fingerprintui/KeyguardService;'
TOUCH_LOG = b'intercept touch event(action: %d, %d, %d)'


def uleb(b, o):
    r = s = 0
    while True:
        x = b[o]; o += 1
        r |= (x & 0x7f) << s
        if x < 0x80:
            return r, o
        s += 7


class Dex:
    def __init__(self, d):
        self.d = d
        self.sid_sz, self.sid_off, self.tid_sz, self.tid_off = struct.unpack_from('<IIII', d, 56)
        (self.pid_sz, self.pid_off, self.fid_sz, self.fid_off,
         self.mid_sz, self.mid_off, self.cd_sz, self.cd_off) = struct.unpack_from('<IIIIIIII', d, 72)
        self.strings = []
        for i in range(self.sid_sz):
            p = struct.unpack_from('<I', d, self.sid_off + 4 * i)[0]
            n, p = uleb(d, p)
            self.strings.append(bytes(d[p:p + n]))
        self.types = [self.strings[struct.unpack_from('<I', d, self.tid_off + 4 * i)[0]]
                      for i in range(self.tid_sz)]

    def proto_str(self, idx):
        _, rt, po = struct.unpack_from('<III', self.d, self.pid_off + 12 * idx)
        args = b''
        if po:
            cnt = struct.unpack_from('<I', self.d, po)[0]
            for k in range(cnt):
                args += self.types[struct.unpack_from('<H', self.d, po + 4 + 2 * k)[0]]
        return b'(' + args + b')' + self.types[rt]

    def method(self, i):
        c, p, n = struct.unpack_from('<HHI', self.d, self.mid_off + 8 * i)
        return self.types[c], self.strings[n], self.proto_str(p)

    def field(self, i):
        c, t, n = struct.unpack_from('<HHI', self.d, self.fid_off + 8 * i)
        return self.types[c], self.types[t], self.strings[n]

    def classes(self):
        """yield (class_type, superclass_type, [(method_idx, code_off), ...])"""
        d = self.d
        for i in range(self.cd_sz):
            ci, _, si, _, _, _, cdata, _ = struct.unpack_from('<8I', d, self.cd_off + 32 * i)
            if not cdata:
                continue
            o = cdata
            sf, o = uleb(d, o); inf, o = uleb(d, o); dm, o = uleb(d, o); vm, o = uleb(d, o)
            for _ in range(sf + inf):
                _, o = uleb(d, o); _, o = uleb(d, o)
            ms = []
            for count in (dm, vm):
                cur = 0
                for _ in range(count):
                    delta, o = uleb(d, o); _, o = uleb(d, o); co, o = uleb(d, o)
                    cur += delta
                    if co:
                        ms.append((cur, co))
            sup = self.types[si] if si < self.tid_sz else b'?'
            yield self.types[ci], sup, ms

    def insns(self, code_off):
        n = struct.unpack_from('<I', self.d, code_off + 12)[0]
        return code_off + 16, n


def scan(dex, code_off):
    """Cheap scan of one method body: const/16 literals, const-string indices,
    iget-object field indices.  Aligned decoding is not needed - we only want
    to know whether a value is referenced anywhere in the body."""
    base, n = dex.insns(code_off)
    d = dex.d
    consts, strs, fields = set(), set(), set()
    for p in range(base, base + 2 * n, 2):
        op = d[p]
        if op == 0x13:                                   # const/16 vAA, #+BBBB
            consts.add(struct.unpack_from('<H', d, p + 2)[0])
        elif op == 0x1a:                                 # const-string vAA, str@BBBB
            strs.add(struct.unpack_from('<H', d, p + 2)[0])
        elif op == 0x54:                                 # iget-object vA,vB, field@CCCC
            fields.add(struct.unpack_from('<H', d, p + 2)[0])
    return consts, strs, fields


def main():
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    apk = sys.argv[1]
    zf = zipfile.ZipFile(apk)
    dexes = [i.filename for i in zf.infolist() if i.filename.endswith('.dex')]
    if len(dexes) != 1:
        raise SystemExit(f'expected a single classes.dex, found {dexes}')
    dex = Dex(bytearray(zf.read(dexes[0])))

    # --- KeyguardService: the manifest-declared class, never obfuscated ------
    try:
        str_idx = dex.strings.index(TOUCH_LOG)
    except ValueError:
        raise SystemExit(f'{TOUCH_LOG!r} not in this apk - it is not the FingerprintUI '
                         'this fix was written for')
    touch = None
    for cls, _, ms in dex.classes():
        if cls != KGSVC:
            continue
        for midx, co in ms:
            if str_idx in scan(dex, co)[1]:
                _, name, proto = dex.method(midx)
                if proto == b'(III)V':
                    touch = (name, proto)
    if not touch:
        raise SystemExit('could not find the touch dispatcher in KeyguardService')

    # --- the acquired dispatcher: unique holder of all three vendor codes ----
    kg_fields = {i for i in range(dex.fid_sz) if dex.field(i)[1] == KGSVC}
    hits = []
    for cls, sup, ms in dex.classes():
        for midx, co in ms:
            consts, _, fields = scan(dex, co)
            if all(v in consts for v in VENDOR_CODES) and (fields & kg_fields):
                fid = sorted(fields & kg_fields)[0]
                hits.append((cls, sup, midx, fid))
    if len(hits) != 1:
        raise SystemExit(
            f'expected exactly one acquired dispatcher, found {len(hits)}:\n' +
            ''.join(f'    {c.decode()} -> {dex.method(m)[1].decode()}\n' for c, _, m, _ in hits))
    cls, sup, midx, fid = hits[0]
    _, mname, mproto = dex.method(midx)
    fcls, _, fname = dex.field(fid)

    c = cls.decode(); s = sup.decode()
    mn = mname.decode(); mp = mproto.decode()
    fc = fcls.decode(); fn = fname.decode()
    tn = touch[0].decode()

    print()
    print('  FOUND, in this apk:')
    print(f'    acquired dispatcher : {c}->{mn}{mp}')
    print(f'    its superclass      : {s}')
    print(f'    KeyguardService fld : {fc}->{fn}:{KGSVC.decode()}')
    print(f'    touch dispatcher    : {KGSVC.decode()}->{tn}(III)V')
    print()
    print('  Open this file after baksmali:')
    print(f'    smali/{c[1:-1]}.smali')
    print(f'  find `.method public {mn}{mp}`, change its `.locals N` header to')
    print('  `.registers 6`, and paste this block immediately after the')
    print(f'  `invoke-super` line at the top of the method:')
    print()
    print('# ---- 8< ---- paste from here ----')
    print(f'    const/16 v0, 0x3e9')
    print(f'    if-ne p1, v0, :fodanim_up')
    print(f'    iget-object v0, p0, {fc}->{fn}:{KGSVC.decode()}')
    print(f'    const/4 v1, 0x0')
    print(f'    invoke-virtual {{v0, v1, v1, v1}}, {KGSVC.decode()}->{tn}(III)V')
    print(f'    goto :fodanim_done')
    print(f'    :fodanim_up')
    print(f'    const/16 v0, 0x3ea')
    print(f'    if-ne p1, v0, :fodanim_done')
    print(f'    iget-object v0, p0, {fc}->{fn}:{KGSVC.decode()}')
    print(f'    const/4 v1, 0x1')
    print(f'    const/4 v2, 0x0')
    print(f'    invoke-virtual {{v0, v1, v2, v2}}, {KGSVC.decode()}->{tn}(III)V')
    print(f'    :fodanim_done')
    print('# ---- 8< ---- to here ----')
    print()
    print('  0x3e9 = 1001 = finger down -> touch action 0 (DOWN)')
    print('  0x3ea = 1002 = finger up   -> touch action 1 (UP)')
    print('  The x/y arguments are 0,0: this dispatcher only cares about the')
    print('  action, the sensor position comes from the overlay geometry.')
    print()
    print('  `.registers 6` covers p0/p1 (2) plus v0/v1/v2 (3) with one spare.')
    print('  If the method already declares more registers than that, keep the')
    print('  larger value - never shrink it.')
    print()
    print('  Then rebuild classes.dex with smali and run:')
    print('    repack_dex_into_apk.py <FingerprintUI.apk> <new classes.dex>')


if __name__ == '__main__':
    main()
