#!/usr/bin/env python3
"""vendor/lib64/libsensorndkbridge.so (OnePlus 13): stop vendor sensor clients from aborting on
vivo-formatted sensor events (Round 15).

vivo's system libsensorserviceaidl convertFromSensorEvent sends light (type 5) and types
3/6/7/8/11/36 as EventPayload `data` (tag 10, 16 floats from Event+0x18). The OnePlus bridge's
convertToSensorEvent wants `scalar` (tag 4) for light and asserts "bad access: a wrong tag".
After R14c registered a type-5 light sensor, the display composer (libhwcsensor HWCLightCallbak)
aborted on every lux event -> composer restart loop, screen off/on at boot animation.

  0xc070  b.ne 0xc810 (scalar tag check)  -> nop      : read the float at Event+0x18 for every
          scalar-type sensor. data[0] and scalar share that offset, so light gets the real lux.
  0xc910  adrp x3 (shared assert tail)     -> b 0xc2f4 : any other tag mismatch returns normally
          (event already zero-filled; x20 still holds TPIDR on every path into the tail).
Same idea as system libsensorservice round 10a. Usage: patch_sensorndkbridge.py <in.so> <out.so>"""
import struct, sys

P = [  # (offset, original, new)
    (0xc070, 0x54003d01, 0xd503201f),  # b.ne 0xc810 -> nop
    (0xc910, 0x90ffffc3, 0x17fffe79),  # adrp x3,0x4000 -> b 0xc2f4
]
d = bytearray(open(sys.argv[1], 'rb').read())
for off, old, new in P:
    cur = struct.unpack_from('<I', d, off)[0]
    if cur == new:
        continue
    if cur != old:
        sys.exit('0x%x: have %08x, expected %08x (different build?)' % (off, cur, old))
    struct.pack_into('<I', d, off, new)
open(sys.argv[2], 'wb').write(d)
print('ok')
