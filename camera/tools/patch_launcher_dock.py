#!/usr/bin/env python3
"""Round 13: point BBKLauncher2's default dock (hotseat, container -101) camera slot at
OnePlus Camera. vivo camera stays installed and in the app drawer.

Binary-XML edit: the target strings are shorter than the originals, so each is rewritten
in place inside the string pool (new length prefix + NUL), keeping every offset valid.
Only layouts where those strings are referenced by hotseat favorites alone are touched.
APK: entries rewritten, original APK Signing Block spliced back (system app, scanned
without verification), same as round 11 Vivo3rdAlgoService / OS6 round 53.
"""
import struct, sys, zipfile, importlib.util
spec = importlib.util.spec_from_file_location('np', str(__import__('pathlib').Path(__file__).resolve().parents[2] / 'common' / 'patch_nightpearl_aod.py'))
np = importlib.util.module_from_spec(spec); spec.loader.exec_module(np)

OLD_PKG, NEW_PKG = 'com.android.camera', 'com.oplus.camera'
OLD_CLS, NEW_CLS = 'com.android.camera.CameraActivity', 'com.oplus.camera.Camera'

def parse_pool(d, off):
    typ, hsz, size, cnt, scnt, flags, sstart, stystart = struct.unpack_from('<HHIIIIII', d, off)
    assert typ == 1
    utf8 = bool(flags & 0x100)
    offs = struct.unpack_from('<%dI' % cnt, d, off + hsz)
    strs, locs = [], []
    for o in offs:
        p = off + sstart + o
        if utf8:
            n = d[p]; q = p + 1
            if n & 0x80: q += 1
            m = d[q]; q2 = q + 1
            if m & 0x80: m = ((m & 0x7f) << 8) | d[q2]; q2 += 1
            strs.append(d[q2:q2 + m].decode('utf-8')); locs.append((p, q2 - p, m))
        else:
            n = struct.unpack_from('<H', d, p)[0]; q = p + 2
            if n & 0x8000: n = ((n & 0x7fff) << 16) | struct.unpack_from('<H', d, q)[0]; q += 2
            strs.append(d[q:q + 2 * n].decode('utf-16le')); locs.append((p, q - p, n))
    return utf8, strs, locs, off + size

def walk(d):
    """yield (element_name, {attr_name: (raw_idx, data_type, data)})"""
    typ, hsz, size = struct.unpack_from('<HHI', d, 0)
    assert typ == 3
    utf8, strs, locs, p = parse_pool(d, hsz)
    while p < len(d):
        ct, ch, cs = struct.unpack_from('<HHI', d, p)
        if ct == 0x102:  # START_ELEMENT
            ns, name, aoff, asz, acnt = struct.unpack_from('<iiHHH', d, p + 16)
            attrs = {}
            for i in range(acnt):
                a = p + 16 + aoff + i * asz
                ans, aname, araw, vsz, z, vtype, vdata = struct.unpack_from('<iiiHBBI', d, a)
                attrs[strs[aname]] = (araw, vtype, vdata)
            yield strs[name], attrs
        p += cs
    return

def patch_xml(d):
    utf8, strs, locs, _ = parse_pool(d, struct.unpack_from('<HHI', d, 0)[1])
    want = {OLD_PKG: NEW_PKG, OLD_CLS: NEW_CLS}
    idx = {s: i for i, s in enumerate(strs) if s in want}
    if OLD_PKG not in idx: return None, 'no camera'
    hot, other = 0, 0
    for el, at in walk(d):
        refs = {v[0] for v in at.values()} | {v[2] for v in at.values() if v[1] == 3}
        if refs & set(idx.values()):
            if el == 'favorite' and at.get('container', (0, 0, 0))[0] >= 0 and strs[at['container'][0]] == '-101':
                hot += 1
            else:
                other += 1
    if hot == 0 or other: return None, 'hotseat=%d other=%d' % (hot, other)
    d = bytearray(d)
    for old, i in idx.items():
        p, hlen, n = locs[i]
        new = want[old]
        if utf8:
            b = new.encode('utf-8'); assert len(b) < 0x80
            d[p:p + 2] = bytes([len(new), len(b)])
            assert hlen == 2
            d[p + 2:p + 2 + n + 1] = b + b'\0' * (n + 1 - len(b))
        else:
            assert hlen == 2
            struct.pack_into('<H', d, p, len(new))
            d[p + 2:p + 2 + 2 * n + 2] = new.encode('utf-16le') + b'\0' * (2 * n + 2 - 2 * len(new))
    return bytes(d), 'patched %d hotseat favorite(s)' % hot

def main(src, out):
    z = zipfile.ZipFile(src)
    new = {}
    for n in z.namelist():
        if n.startswith('res/') and n.endswith('.xml'):
            d = z.read(n)
            if OLD_PKG.encode() not in d and OLD_PKG.encode('utf-16le') not in d: continue
            try: r, why = patch_xml(d)
            except AssertionError: continue
            print(n, why)
            if r: new[n] = r
    if not new: sys.exit('nothing patched')
    sig = np.extract_sigblock(src)
    zin = zipfile.ZipFile(src); zout = zipfile.ZipFile(out, 'w')
    for info in zin.infolist():
        data = new.get(info.filename) or zin.read(info)
        ni = zipfile.ZipInfo(info.filename, date_time=info.date_time)
        for a in ('compress_type', 'external_attr', 'internal_attr', 'create_system', 'create_version', 'extract_version'):
            setattr(ni, a, getattr(info, a))
        ni.flag_bits = info.flag_bits & ~0x08
        if info.compress_type == zipfile.ZIP_STORED:
            ni.extra = np.align_extra(zout.fp.tell() + 30 + len(ni.filename.encode()))
        zout.writestr(ni, data)
    zout.close()
    if sig: np.splice_sigblock(out, sig)
    print('signing block', 'kept' if sig else 'ABSENT')

if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
