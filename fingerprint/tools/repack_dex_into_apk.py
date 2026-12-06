#!/usr/bin/env python3
"""Put a rebuilt classes.dex back into an apk without disturbing anything else.

    usage: repack_dex_into_apk.py <apk> <new classes.dex> [-o out.apk]

    With no -o the apk is replaced in place (a .orig copy is kept beside it).

WHY NOT JUST `zip -u`
    Three things have to survive a repack of a system apk, and the ordinary zip
    tools break at least one of them:

      * THE APK SIGNING BLOCK.  It sits between the last entry and the central
        directory.  Every normal zip writer drops it.  Android skips signature
        verification for apks on a system partition, but the block still has to
        be there and structurally intact, so this script copies it over
        verbatim and fixes up the central-directory offset around it.

      * ENTRY ORDER AND COMPRESSION.  Each entry is copied with its original
        compression method and its already-compressed bytes - nothing is
        re-deflated, so no entry silently changes size or method.

      * ALIGNMENT OF STORED ENTRIES.  resources.arsc and uncompressed .so files
        are mmapped straight out of the apk and must stay aligned (4 bytes in
        general, 16 KiB for a native library, which also covers 4 KiB devices).
        Padding is recomputed into each local header's extra field, the same
        thing zipalign does.

    The result is not re-signed, and must not be.  Do not run apksigner on it.

SPDX-License-Identifier: Apache-2.0
"""
import os, shutil, struct, sys, zipfile

MAGIC = b'APK Sig Block 42'
SO_ALIGN, DEFAULT_ALIGN = 16384, 4


def signing_block(blob):
    """(bytes, ) of the APK Signing Block, or None."""
    eocd = blob.rfind(b'PK\x05\x06')
    if eocd < 0:
        raise SystemExit('no EOCD - not a zip')
    cd_size, cd_off = struct.unpack_from('<II', blob, eocd + 12)
    if blob[cd_off - 16:cd_off] != MAGIC:
        return None
    size_at_end = struct.unpack_from('<Q', blob, cd_off - 24)[0]
    start = cd_off - 8 - size_at_end
    size_at_start = struct.unpack_from('<Q', blob, start)[0]
    if size_at_start != size_at_end:
        raise SystemExit('signing block size fields disagree')
    return blob[start:cd_off]


def raw_entry(blob, zi):
    """(local header extra-field-stripped name, raw stored/deflated bytes)"""
    h = zi.header_offset
    if blob[h:h + 4] != b'PK\x03\x04':
        raise SystemExit(f'bad local header for {zi.filename}')
    # A data descriptor (flag bit 3) means the local header carries zeroes for
    # crc/sizes and the real values trail the data.  The central directory is
    # authoritative either way, so read the length from there and simply do not
    # copy the trailing descriptor - the rewritten local header has the sizes.
    nlen, elen = struct.unpack_from('<HH', blob, h + 26)
    start = h + 30 + nlen + elen
    return blob[start:start + zi.compress_size]


def align_for(name):
    return SO_ALIGN if name.endswith('.so') else DEFAULT_ALIGN


def main():
    args = [a for a in sys.argv[1:] if a != '-o']
    out = None
    if '-o' in sys.argv:
        out = sys.argv[sys.argv.index('-o') + 1]
        args = [a for a in args if a != out]
    if len(args) != 2:
        raise SystemExit(__doc__)
    apk, dexpath = args

    blob = open(apk, 'rb').read()
    newdex = open(dexpath, 'rb').read()
    if newdex[:4] != b'dex\n':
        raise SystemExit(f'{dexpath} is not a dex file')
    zf = zipfile.ZipFile(apk)
    infos = zf.infolist()
    if not any(i.filename == 'classes.dex' for i in infos):
        raise SystemExit('no classes.dex in this apk')
    sig = signing_block(blob)
    print(f'    entries        : {len(infos)}')
    print(f'    signing block  : {len(sig) if sig else 0} bytes'
          f'{"" if sig else "  (none - nothing to preserve)"}')

    body = bytearray()
    central = bytearray()
    for zi in infos:
        name = zi.filename.encode()
        if zi.filename == 'classes.dex':
            data = newdex
            csize = usize = len(newdex)
            method = 0                       # keep the dex stored
            crc = zipfile.crc32(newdex) & 0xffffffff
            print(f'    classes.dex    : {zi.file_size} -> {usize} bytes')
        else:
            data = raw_entry(blob, zi)
            csize, usize, method, crc = zi.compress_size, zi.file_size, zi.compress_type, zi.CRC

        extra = b''
        if method == 0:
            a = align_for(zi.filename)
            pad = -(len(body) + 30 + len(name)) % a
            extra = b'\0' * pad

        off = len(body)
        body += struct.pack('<IHHHHHIIIHH', 0x04034B50, zi.extract_version,
                            zi.flag_bits & ~0x08, method,
                            0, 0,                      # keep mtime deterministic
                            crc, csize, usize, len(name), len(extra))
        body += name + extra + data

        central += struct.pack('<IHHHHHHIIIHHHHHII', 0x02014B50, zi.create_version,
                               zi.extract_version, zi.flag_bits & ~0x08, method,
                               0, 0, crc, csize, usize,
                               len(name), 0, 0, 0, 0, zi.external_attr, off)
        central += name

    cd_off = len(body) + (len(sig) if sig else 0)
    blob_out = bytes(body) + (sig if sig else b'') + bytes(central)
    blob_out += struct.pack('<IHHHHIIH', 0x06054B50, 0, 0,
                            len(infos), len(infos), len(central), cd_off, 0)

    target = out or apk
    if not out:
        shutil.copy2(apk, apk + '.orig')
        print(f'    backup         : {apk}.orig')
    open(target, 'wb').write(blob_out)

    # prove the result parses and still carries the block
    z = zipfile.ZipFile(target)
    bad = z.testzip()
    if bad:
        raise SystemExit(f'repacked apk fails its own CRC check at {bad}')
    if sig and signing_block(open(target, 'rb').read()) != sig:
        raise SystemExit('signing block did not survive the repack')
    print(f'    written        : {target} ({len(blob_out)} bytes, '
          f'{len(z.infolist())} entries, zip check OK)')


if __name__ == '__main__':
    main()
