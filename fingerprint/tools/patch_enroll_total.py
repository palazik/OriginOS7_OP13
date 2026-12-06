#!/usr/bin/env python3
"""Make the vivo fingerprint enrolment UI ask for as many samples as the
OnePlus fingerprint HAL actually wants.

    usage: patch_enroll_total.py <path to FingerprintSettings.apk>
           patch_enroll_total.py --dry-run <path>
           patch_enroll_total.py --samples 20 <path>      (default 20)

WHY
    The enrolment UI has a hard-coded table of "how many presses does one
    finger take", keyed on the sensor type:

        rear / unknown        12
        under-display         15      <-- the one that matters here
        power button          20

    The OnePlus UFF HAL wants 20 for its under-display sensor: every
    onEnrollResult sequence starts at remaining=19 and counts down to 0.

    So the UI reaches its own total of 15 - and shows the "all done" screen -
    while the framework still has remaining=5.  AOSP's FingerprintEnrollClient
    keeps all three of these inside `if (remaining == 0)`:

        mSensorOverlays.hide(sensorId)
        onAuthenticationStopped(...)
        notifyLastEnrollmentTime()

    None of them run at remaining=5, so the sensor overlay correctly stays on
    screen and the template is never committed.  Leaving the page at that point
    throws the fingerprint away; pressing five more times finishes it properly.

    Raising the under-display total from 15 to 20 lines the two up.

WHAT IT TOUCHES
    One 16-bit literal.  `const/16` is a fixed-width instruction, so the dex
    does not change length, and classes.dex is stored (not deflated) inside the
    apk - which means the file is rewritten in place and the APK Signing Block
    is never disturbed.  Exactly 33 bytes of the apk change: the literal, the
    dex header's adler32 and sha1, and the entry's crc32 in the local and
    central directory headers.

    The method is found by shape, not by name, so obfuscation renaming the
    class does not matter.

SPDX-License-Identifier: Apache-2.0
"""
import hashlib, struct, sys, zipfile, zlib

OLD_UNDER_DISPLAY = 15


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

    def proto(self, idx):
        _, rt, po = struct.unpack_from('<III', self.d, self.pid_off + 12 * idx)
        args = []
        if po:
            cnt = struct.unpack_from('<I', self.d, po)[0]
            args = [self.types[struct.unpack_from('<H', self.d, po + 4 + 2 * k)[0]]
                    for k in range(cnt)]
        return self.types[rt], args

    def methods(self):
        """yield (method_idx, class_type, name, return_type, args)"""
        for i in range(self.mid_sz):
            c, p, n = struct.unpack_from('<HHI', self.d, self.mid_off + 8 * i)
            rt, args = self.proto(p)
            yield i, self.types[c], self.strings[n], rt, args

    def code_offsets(self):
        """map method_idx -> code_item offset, for every method with a body"""
        out = {}
        d = self.d
        for i in range(self.cd_sz):
            cdata = struct.unpack_from('<I', d, self.cd_off + 32 * i + 24)[0]
            if not cdata:
                continue
            o = cdata
            sf, o = uleb(d, o); inf, o = uleb(d, o); dm, o = uleb(d, o); vm, o = uleb(d, o)
            for _ in range(sf):
                _, o = uleb(d, o); _, o = uleb(d, o)
            for _ in range(inf):
                _, o = uleb(d, o); _, o = uleb(d, o)
            for count in (dm, vm):
                cur = 0
                for _ in range(count):
                    delta, o = uleb(d, o); _, o = uleb(d, o); co, o = uleb(d, o)
                    cur += delta
                    if co:
                        out[cur] = co
        return out


def const16_sites(d, code_off, value):
    """offsets of every `const/16 vAA, #value` in this method's insns"""
    insns_sz = struct.unpack_from('<I', d, code_off + 12)[0]
    base = code_off + 16
    return [p for p in range(base, base + 2 * insns_sz, 2)
            if d[p] == 0x13 and struct.unpack_from('<H', d, p + 2)[0] == value]


def find_target(dex, old, new):
    """The sample-count table: a static (Context)I whose body holds the three
    totals 12 / 15 / 20.  Returns (code_off, patch_offset)."""
    codes = dex.code_offsets()
    hits = []
    for midx, cls, name, rt, args in dex.methods():
        if rt != b'I' or args != [b'Landroid/content/Context;']:
            continue
        co = codes.get(midx)
        if not co:
            continue
        if (const16_sites(dex.d, co, 12) and const16_sites(dex.d, co, old)
                and const16_sites(dex.d, co, 20)):
            hits.append((cls, name, co))
    if len(hits) != 1:
        raise SystemExit(
            f'expected exactly one sample-count table, found {len(hits)}:\n' +
            ''.join(f'    {c.decode()}->{n.decode()}\n' for c, n, _ in hits) +
            '  Patch it by hand - look for the method returning 12 / 15 / 20 by sensor type.')
    cls, name, co = hits[0]
    sites = const16_sites(dex.d, co, old)
    if len(sites) != 1:
        raise SystemExit(f'expected one `const/16 #{old}` in {cls.decode()}->{name.decode()}, '
                         f'found {len(sites)}')
    print(f'    table    : {cls.decode()}->{name.decode()}(Context)I')
    return co, sites[0]


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('-')]
    dry = '--dry-run' in sys.argv or '-n' in sys.argv
    new = 20
    if '--samples' in sys.argv:
        new = int(sys.argv[sys.argv.index('--samples') + 1])
        args = [a for a in args if a != str(new)]
    if len(args) != 1:
        raise SystemExit(__doc__)
    apk = args[0]

    zi = [i for i in zipfile.ZipFile(apk).infolist() if i.filename == 'classes.dex']
    if len(zi) != 1:
        raise SystemExit('expected a single classes.dex in the apk')
    zi = zi[0]
    if zi.compress_type != 0:
        raise SystemExit(
            'classes.dex is deflated in this apk, so it cannot be rewritten in place.\n'
            '  Repack it with classes.dex STORED, or patch by hand.')

    raw = bytearray(open(apk, 'rb').read())
    h = zi.header_offset
    assert raw[h:h + 4] == b'PK\x03\x04', 'bad local file header'
    nlen, elen = struct.unpack_from('<HH', raw, h + 26)
    start = h + 30 + nlen + elen
    end = start + zi.file_size
    assert raw[start:start + 4] == b'dex\n', 'no dex at the computed offset'
    print(f'    dex      : apk+{start:#x}, {zi.file_size} bytes, stored')

    d = bytearray(raw[start:end])
    dex = Dex(d)
    _, patch_at = find_target(dex, OLD_UNDER_DISPLAY, new)
    print(f'    literal  : dex+{patch_at + 2:#x}  {OLD_UNDER_DISPLAY} -> {new}')
    if dry:
        print('    --dry-run: nothing written')
        return
    struct.pack_into('<H', d, patch_at + 2, new)

    d[12:32] = hashlib.sha1(bytes(d[32:])).digest()
    struct.pack_into('<I', d, 8, zlib.adler32(bytes(d[12:])))
    assert len(d) == zi.file_size
    raw[start:end] = d

    crc = zlib.crc32(bytes(d)) & 0xffffffff
    struct.pack_into('<I', raw, h + 14, crc)
    eocd = raw.rfind(b'PK\x05\x06')
    p = struct.unpack_from('<I', raw, eocd + 16)[0]
    while raw[p:p + 4] == b'PK\x01\x02':
        n, e, c = struct.unpack_from('<HHH', raw, p + 28)
        if bytes(raw[p + 46:p + 46 + n]) == b'classes.dex':
            struct.pack_into('<I', raw, p + 16, crc)
            break
        p += 46 + n + e + c
    else:
        raise SystemExit('classes.dex missing from the central directory')

    open(apk, 'wb').write(raw)
    print(f'    written  : {apk} (size unchanged, signing block untouched)')


if __name__ == '__main__':
    main()
