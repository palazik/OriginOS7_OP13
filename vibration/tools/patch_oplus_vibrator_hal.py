#!/usr/bin/env python3
"""Round 13: make /odm/bin/hw/vendor.oplus.hardware.vibrator-service play OriginOS haptics
with ColorOS's own waveforms and ColorOS's own mapping rules. odm only, no jar edits.

Measured on device (service call to IVibrator/default, perform = txn 4):
  perform(0, MEDIUM)   -> ok, 31 ms, driver logs "custom data 0"     (HAL works)
  perform(0, 128)      -> EX_UNSUPPORTED_OPERATION (-7)  <- vivo passes stepless 10..255
  perform(113|139|10000, MEDIUM) -> EX_SERVICE_SPECIFIC (-8) <- vivo ids not in the effect json
so every OriginOS haptic ended as IGNORED_UNSUPPORTED / failed.

Patches (all paths that currently fail; perform(0..12, 0..2) behaviour kept except CLICK):
 A perform(): strength >= 3 accepted                         (0x9530 b.hs -> nop)
 B playEffect(): strength > 2 -> magnitude = s << 7          (0x1075c)
 D play(): effect id remap before EffectManager::findEffect  (0x1044c -> cave)
      10000..19999 (vivo touch_vibration_style=1 offset) -> id-10000 in the ODM soft set
      0 (AOSP CLICK) -> ColorOS waveform 1 "weakest short"   (oplus-services
         VibrationEffectConvertor.convertSingleClickPrebaked: CLICK -> effect 0 -> waveform 1)
 D2 vivo-only ids >= 21 -> ColorOS waveform 2 directly (13-fix: same-number OnePlus effects are
      unrelated: vivo 56 fingerprint played OP 56 = triple pulse, vivo 52 played a 3 s pattern)
 C play(): effect not found -> same id in def set -> ColorOS waveform 2 "weak short"
      (what ColorOS plays for LONG_PRESS/VIRTUAL_KEY/KEYBOARD_TAP,
       OplusHapticFeedbackVibrationProvider -> effect 1 -> waveform 2)
 E play(-1, ms) i.e. on(ms): ColorOS getEffectIdFromTiming
      1..12 ms -> waveform 7, 13..52 -> waveform 2, 53..102 -> waveform 6, else constant
Round 13b additions (from ColorOS captures on this phone):
 - effect magnitude = min(strength level, 0x2906). On this path the driver sets
   Vmax = magnitude * 7488 / 32767 mV (measured: 0x1680 -> 1316, 0x1800 -> 1404 mV), so the cap is
   2400 mV = what ColorOS plays its haptic effects at on this phone (kmsg "Set Vmax to 2400 mV";
   driver limit vmax_mv = 3600). 13-fix: the first cap 0x6aa9 allowed ~6.2 V at high vivo intensity.
 - style follows vivo's own Settings.System touch_vibration_style: vivo adds 10000 to every
   effect id when it is 1 -> OnePlus soft set (incl. the waveform-2 fallback), otherwise def set.
   (13-fix: earlier build read vendor.ohaptics.style and dropped vivo's offset, and the fallback
   for vivo-only ids (129/130...) always used the def set, so neither switch did anything.)
Round 14b: D3 vivo ring/notification/alarm ids 301..521 -> effect 2000+id, def set: sound-synced
      tracks made by tools/gen_ring_haptics.py from OriginOS's own sounds (was: one waveform-2 tap)
Code cave: zero padding after .plt (0x11bc0), RX PT_LOAD filesz/memsz extended over it.
"""
import struct, sys, hashlib
STOCK_MD5 = 'be66c77fa7e3d27a2ad8bfbf2aee8aef'
src, out = sys.argv[1], sys.argv[2]
d = bytearray(open(src, 'rb').read())
assert hashlib.md5(d).hexdigest() == STOCK_MD5, 'not the stock OP13 HAL'
rd = lambda o: struct.unpack_from('<I', d, o)[0]
def wr(o, v): struct.pack_into('<I', d, o, v)
def b(s, t, link=False): return (0x94000000 if link else 0x14000000) | (((t - s) // 4) & 0x3ffffff)
def bcond(s, t, c): return 0x54000000 | ((((t - s) // 4) & 0x7ffff) << 5) | c
def cbz(s, t, rt, nz=False, x=False): return (0xb4000000 if x else 0x34000000) | (0x01000000 if nz else 0) | ((((t - s) // 4) & 0x7ffff) << 5) | rt
def movz(r, imm): return 0x52800000 | (imm << 5) | r
def adr(s_, t, rd_):
    off = t - s_
    return 0x10000000 | ((off & 3) << 29) | (((off >> 2) & 0x7ffff) << 5) | rd_
def cmp_imm(rn, imm): return 0x7100001f | (imm << 10) | (rn << 5)
EQ, NE, HS, LT, HI, LS = 0, 1, 2, 11, 8, 9
FIND = 0x11af8   # EffectManager::findEffect@plt
NOP = 0xd503201f

# originals
assert rd(0x9530) == bcond(0x9530, 0x9558, HS)
assert rd(0x1075c) == 0x12800000 and rd(0x10760) == 0xd65f03c0
assert rd(0x10330) == 0x310006bf and rd(0x1033c) == bcond(0x1033c, 0x103fc, EQ)
assert rd(0x1044c) == 0x2a1503e1 and rd(0x10450) == b(0x10450, FIND, True)
assert rd(0x10454) == 0xaa0003f6 and rd(0x10458) == cbz(0x10458, 0x10468, 0, x=True)

wr(0x9530, NOP)                                   # A
wr(0x1075c, 0x53196108); wr(0x10760, b(0x10760, 0x10750))   # B: lsl w8,w8,#7 ; b

cave = 0x11bc0
prog = []          # list of (label|None, insn or callable(addr)->insn)
def emit(x, label=None): prog.append((label, x))
L = {}
# ---- D: ColorOS strength + O-Haptics style + id remap, before findEffect ----
#   x19 = InputFFDevice, w21 = effect id, ff_effect built at [sp+0x20] (magnitude @ +0x34)
emit(0x79402e69, 'D')                             # ldrh w9, [x19,#0x16]  (strength/amplitude level)
emit(movz(10, 0x2906))                            # mov  w10, #0x2906  -> Vmax 2400 mV max (ColorOS)
emit(0x6b0a013f)                                  # cmp  w9, w10
emit(0x1a8a3129)                                  # csel w9, w9, w10, lo  (min)
emit(0x79006be9)                                  # strh w9, [sp,#0x34]   ff periodic magnitude
emit(0x91010260)                                  # add  x0, x19, #0x40   (findEffect this)
emit(0x2a1503e1)                                  # mov  w1, w21
emit(0x2a1f03e2)                                  # mov  w2, wzr          style: def (crisp)
emit(movz(8, 10000))                              # vivo touch_vibration_style=1 adds 10000
emit(0x6b0802a9)                                  # subs w9, w21, w8
emit(lambda a: bcond(a, L['Dn'], LT))
emit(0x6b08013f)                                  # cmp  w9, w8
emit(lambda a: bcond(a, L['Dn'], HS))
emit(0x2a0903e1)                                  # mov  w1, w9           base id
emit(movz(2, 1))                                  # mov  w2, #1           style: soft (gentle)
emit(0x51000000 | (301 << 10) | (1 << 5) | 9, 'Dn')  # sub w9, w1, #301
emit(cmp_imm(9, 521 - 301))                       # vivo ring/notification/alarm ids 301..521
emit(lambda a: bcond(a, L['Dg'], HI))             #   (VxVibrationUtils RingStrMap) ->
emit(0x11000000 | (2000 << 10) | (1 << 5) | 1)    #   add w1, w1, #2000: generated sound-synced
emit(0x2a1f03e2)                                  #   track (gen_ring_haptics.py), def set;
emit(lambda a: b(a, L['Dx']))                     #   no track -> C fallback waveform 2
emit(cmp_imm(1, 20), 'Dg')                        # vivo's own ids (>= 21) mean nothing in the
emit(lambda a: bcond(a, L['Dk'], LS))              #   OnePlus numbering (vivo 56 fingerprint = OP
emit(movz(1, 2))                                  #   triple pulse, vivo 52 = OP 3 s pattern) ->
emit(lambda a: cbz(a, L['Dx'], 1, nz=True), 'Dk') #   waveform 2; cbnz w1, Dx
emit(movz(1, 1))                                  # CLICK -> waveform 1
emit(0x2a024036, 'Dx')                            # orr  w22, w1, w2, lsl #16  (stash id | style<<16)
emit(lambda a: b(a, 0x10450))
# ---- C: not found -> base id in def set -> waveform 2 in the chosen style ----
emit(lambda a: cbz(a, L['Cf'], 0, nz=True, x=True), 'C')   # cbnz x0, Cf
emit(0x91010260)                                  # add x0, x19, #0x40
emit(0x12003ec1)                                  # and w1, w22, #0xffff
emit(0x2a1f03e2)                                  # mov w2, wzr
emit(lambda a: b(a, FIND, True))
emit(lambda a: cbz(a, L['Cf'], 0, nz=True, x=True))
emit(0x91010260)
emit(movz(1, 2))
emit(0x53107ec2)                                  # lsr w2, w22, #16  (style)
emit(lambda a: b(a, FIND, True))
emit(0xaa0003f6, 'Cf')                            # mov x22, x0
emit(lambda a: b(a, 0x10458))
# ---- E: on(ms) -> ColorOS timing waveforms (w21 = -1, w23 = ms) ----
emit(0x310006bf, 'E')                             # cmn w21, #1
emit(lambda a: bcond(a, 0x10340, NE))
emit(lambda a: cbz(a, 0x103fc, 23))               # cbz w23 -> constant/stop
emit(cmp_imm(23, 12)); emit(lambda a: bcond(a, L['E2'], HI))
emit(movz(21, 7)); emit(lambda a: b(a, 0x10340))
emit(cmp_imm(23, 52), 'E2'); emit(lambda a: bcond(a, L['E3'], HI))
emit(movz(21, 2)); emit(lambda a: b(a, 0x10340))
emit(cmp_imm(23, 102), 'E3'); emit(lambda a: bcond(a, 0x103fc, HI))
emit(movz(21, 6)); emit(lambda a: b(a, 0x10340))

for i, (lab, _) in enumerate(prog):
    if lab: L[lab] = cave + 4 * i
end = cave + 4 * len(prog)
assert all(x == 0 for x in d[cave:end]) and end < 0x12000
for i, (_, x) in enumerate(prog):
    a = cave + 4 * i
    wr(a, x(a) if callable(x) else x)
wr(0x1044c, b(0x1044c, L['D']))
wr(0x10454, b(0x10454, L['C']))
wr(0x1033c, b(0x1033c, L['E']))

e_phoff = struct.unpack_from('<Q', d, 0x20)[0]; phnum = struct.unpack_from('<H', d, 0x38)[0]
for i in range(phnum):
    o = e_phoff + 56 * i
    pt, fl, off = struct.unpack_from('<IIQ', d, o)
    if pt == 1 and fl == 5:
        fs = struct.unpack_from('<Q', d, o + 32)[0]; assert off + fs == 0x11bb8
        struct.pack_into('<QQ', d, o + 32, end - off, end - off)
open(out, 'wb').write(d)
print('labels', {k: hex(v) for k, v in L.items()}, 'cave end', hex(end), 'md5', hashlib.md5(d).hexdigest())
