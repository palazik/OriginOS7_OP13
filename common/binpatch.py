#!/usr/bin/env python3
"""Apply a *.patch table (lines: offset old_hex new_hex) to a binary, in place-safe.
Checks every original word first; refuses if the file does not match (wrong build).
usage: binpatch.py <table.patch> <input> <output>"""
import sys
rows = []
for line in open(sys.argv[1]):
    line = line.split('#', 1)[0].strip()
    if line:
        off, old, new = line.split()
        rows.append((int(off, 16), bytes.fromhex(old), bytes.fromhex(new)))
d = bytearray(open(sys.argv[2], 'rb').read())
for off, old, new in rows:
    cur = bytes(d[off:off + len(old)])
    if cur == new: continue
    if cur != old: sys.exit('mismatch at 0x%x: have %s, expected %s (different build?)' % (off, cur.hex(), old.hex()))
    d[off:off + len(new)] = new
open(sys.argv[3], 'wb').write(d)
print('ok, %d patch(es)' % len(rows))
