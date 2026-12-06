#!/usr/bin/env python3
"""sensors.qsh.so: report oplus_amd (Qualcomm absolute motion detector, wakeup, on-change:
1 = stationary, 2 = motion) as vivo TYPE_VIVOMOTION_DETECT 66540, which VivoDaemonService
(h5/d -> isSupportMoveShow) and nightpearl use for "show AOD on movement / hide when still".
Only the type field store is changed (oplus_amd ctor); update_handle() still gets 33171026, so the
handle (0x4ee) is unchanged and cannot collide with pick_up_motion (66538, R12 / OS6 round 86).
In place, same size. Usage: patch_qsh_vivomotion.py <sensors.qsh.so> <out>"""
import struct, sys
P = [  # (offset, original, new)
    (0x802a4, 0x5284ca49, 0x52807d89),  # mov  w9, #0x2652          -> mov  w9, #0x3ec
    (0x802ac, 0x72a03f49, 0x72a00029),  # movk w9, #0x1fa, lsl #16  -> movk w9, #0x1, lsl #16
]
d = bytearray(open(sys.argv[1], 'rb').read())
for off, old, new in P:
    cur = struct.unpack_from('<I', d, off)[0]
    assert cur in (old, new), hex(cur)
    struct.pack_into('<I', d, off, new)
open(sys.argv[2], 'wb').write(d)
print('ok')
