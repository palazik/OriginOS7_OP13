#!/usr/bin/env python3
"""sensors.qsh.so: register the standard ambient light sensor (android.sensor.light, type 5) on
OriginOS. Round 14c.

oplus_ambient_light_module_init (0x403e8) reads ro.vendor.oplus.sensor.high_pwm_rgb and registers
the type-5 light sensor (oplus_ambient_light: lux from the TCS3720 wise_rgb stream with the
OnePlus CWB screen-content compensation) only when the property is NOT "true". OP13 stock sets
it to "true": ColorOS reads the OnePlus-only high_pwm light sensor (33171070) itself, but vivo's
framework (AutomaticBrightnessController / LcmSensorManager) only knows type 5, so it found no
light sensor at all (dumpsys display: mLightSensor=null, lux -1) -> no auto-brightness.
Patch: the "true" branch also registers (cbz -> b to the register block). The property and the
high_pwm sensors stay as they are; nothing else reads the property (grep vendor/odm).
In place, same size. Usage: patch_qsh_light.py <sensors.qsh.so> <out>"""
import struct, sys
P = [  # (offset, original, new)
    (0x40450, 0x34000128, 0x14000019),  # cbz w8, 0x40474 (skip)  ->  b 0x404b4 (register type 5)
]
d = bytearray(open(sys.argv[1], 'rb').read())
for off, old, new in P:
    cur = struct.unpack_from('<I', d, off)[0]
    assert cur in (old, new), hex(cur)
    struct.pack_into('<I', d, off, new)
open(sys.argv[2], 'wb').write(d)
print('ok')
