#!/usr/bin/env python3
"""system/lib64/libsensorservice_ex.so (vivo): keep the OnePlus HAL lux for auto-brightness (Round 16).

VivoFusionImpl::processRealSensor rewrites every light (type 5) event before apps see it:
RootFusion::isUnderLight() is hard-coded true (X300 under-display ALS), so UnderLightImpl::process
runs vivo's X300 under-display algorithm on OP13 data -> data[0] (lux) = 0 -> auto-brightness
pinned at the minimum. (Non-under-display path = calcLuxForProject, X300 per-project table.)
The OnePlus HAL already does its own screen-light compensation (calculate_cwb_compensation_value,
filter_lux), so its lux is passed on untouched to LightPolicyFusion::process (vivo brightness).

  0x5d528  tbz w0,#0,0x5d53c  -> b 0x5d560   (skip UnderLight / calcLuxForProject, keep LightPolicy)
Usage: patch_sensorservice_ex_light.py <in.so> <out.so>"""
import struct, sys
P = [(0x5d528, 0x360000a0, 0x1400000e)]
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
