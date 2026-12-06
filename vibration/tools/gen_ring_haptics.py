#!/usr/bin/env python3
"""Round 14b: ringtone / notification / alarm haptics that follow the sound.

OriginOS (services.jar VxVibrationUtils$RingStrMap) turns the ringtone title into a vivo effect id
(ringtones 301-339, notifications 401-454, alarms 501-521) and sends it to the vibrator HAL as one
ExtPrebaked effect ("ringVibrate", audio-synced; VxVibrationRingHandler restarts it when the sound
loops). vivo's own HAL has a haptic track per sound; the OnePlus HAL has none, so every ringtone
played one short tap.

This script builds the missing tracks from OriginOS's own sound files (system/media/audio):
  multi-band spectral flux -> note onsets -> ~100 ms pulses (louder note = stronger pulse),
  plus a light buzz under loud sustained passages, the same style as ColorOS's haptic_ringtone
  tracks (measured: ~20 % active, short pulses per note).
Waveform = 130 Hz sine (this LRA: t_lra_us = 7692) as signed 8-bit PCM, OnePlus effect-bin format,
written to odm/etc/vibrator/9999/def/effect_<2000+vivo id>.bin and registered in
odm/etc/vibrator/vibrator_effect.json (def_style). The HAL (patch_oplus_vibrator_hal.py) maps vivo
ids 301..521 -> 2000+id; ids without a track fall back to waveform 2. Strength stays capped by the
HAL (Vmax <= 2400 mV).

usage: gen_ring_haptics.py <tree root> [rate_hz]
"""
import array, json, math, os, re, subprocess, sys

TREE = sys.argv[1]
RATE = int(sys.argv[2]) if len(sys.argv) > 2 else 8000
F0 = 130.0
AUD = os.path.join(TREE, 'system/system/media/audio')
OUTD = os.path.join(TREE, 'odm/etc/vibrator/9999/def')
JSON = os.path.join(TREE, 'odm/etc/vibrator/vibrator_effect.json')
ODM_PATH = '/odm/etc/vibrator/9999/def/effect_%d.bin'
BASE = 2000

# services.jar VxVibrationUtils$RingStrMap (title -> vivo effect id)
RING_MAP = {
 'Array Mbira':301,'Blue Meteor Showers':302,'Elec Synth':303,'Harp Bell':304,'High Didi':305,
 'Labyrinth':306,'Limpid Drop':307,'Lovely Xylophone':308,'Marimba':309,'Occarina':310,
 'Resound':311,'Rhythm':312,'Ripples':313,'Scene play':314,'Set out':315,'Spacious':316,
 'Spring Charm':317,'Sunrise View':318,'Sunrise View Dubstep':319,'Sunrise View Harp':320,
 'Sunrise View Lyric':321,'Sunrise View Piano':322,'Sunrise View Relax':323,'Tunk':324,
 'Vintage Ring':325,'Xtreme Tone':326,'Xylophone Roll':327,'Xyl Roll':327,'Fantasy Blue':328,
 'Indomitable Will':329,'Jovi Lifestyle':330,'Jovi Lifestyle Full':331,'Newborn':332,
 'Gamelan':333,'Infinite':334,'Fleeting Moments':335,'Bliss by vivo Ringtone':336,
 'Decisive Rhythm':337,'My Answer':338,'KPL 10th Anniversary Customization':339,
 'Andes':401,'Bell':402,'Bird':403,'Bubble':404,'Childlike':405,'Circle':406,'Cuckoo':407,
 'Default':408,'Dita':409,'Dobe':410,'Doda':411,'DoReMi':412,'Dust':413,'Echo':414,'Grain':415,
 'Harmonic':416,'Klock':417,'Little':418,'Money':419,'MusicBox':420,'Naughty':421,
 'Peristalsis':422,'Promote':423,'Scale':424,'Simple':425,'Surprised':426,'Theme':427,
 'Twist':428,'Unobtrusive':429,'Whisper':430,'Whistle':431,'Arrival':432,'Emergence':433,
 'Transformation':434,'Happy':435,'Arrangement':436,'Encounter':437,'Fresh':438,'Ding':439,
 'SleepWell':440,'Timer':441,'Pervading Light':442,'Fleeting Time':443,'Today':444,
 'Like the Wind':445,'Whirlwind':446,'Discover':447,'Bliss by vivo Notification':448,'Rally':449,
 'Level Up':450,'Pick Up Orbs':451,'Refresh':452,'Star Up':453,
 'KPL 10th Anniversary Customization Notification':454,
 'Beautiful Touching':501,'Clock Alert':502,'Crisp ring':503,'Cycle Oscillation':504,
 'Early in the morning':505,'Fine Day':506,'Flush of dawn':507,'Get Up Action':508,
 'Glassy Lustre':509,'Lights':510,'Moonlight':511,'Morning scene':512,'Sound of the sea':513,
 'Thump':514,'New world':515,'Intense':516,'Spring Is Everywhere':517,'Sunny and Cloudless':518,
 'Canyon Echo':519,'My Answer Alarm':520,'KPL 10th Anniversary Customization Alarm':521,
}
KEY = {k.lower(): v for k, v in RING_MAP.items()}

SR = 4000          # analysis rate
HOP = 40           # 10 ms frames
BANDS = [('lowpass=f=180', 1.3), ('highpass=f=180,lowpass=f=1200', 1.0), ('highpass=f=1200', 0.7)]

def band(path, flt):
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', path, '-ac', '1', '-ar', str(SR),
                          '-af', flt, '-f', 's16le', '-'], check=True, capture_output=True).stdout
    return array.array('h', raw)

def frame_energy(x):
    n = len(x) // HOP
    out = []
    for i in range(n):
        s = 0
        for v in x[i * HOP:(i + 1) * HOP]: s += v * v
        out.append(s / HOP / (32768.0 * 32768.0))
    return out

def envelope(path):
    es = [frame_energy(band(path, f)) for f, _ in BANDS]
    n = min(len(e) for e in es)
    logs = [[10 * math.log10(1e-9 + e[i]) for i in range(n)] for e in es]
    tot = [10 * math.log10(1e-9 + sum(e[i] for e in es)) for i in range(n)]
    peak = max(tot) if tot else 0
    # multi-band spectral flux (vs. max of 2 previous frames: ignores slow swells)
    flux = [0.0] * n
    for i in range(2, n):
        f = 0.0
        for (_, w), l in zip(BANDS, logs):
            d = l[i] - max(l[i - 1], l[i - 2])
            if d > 0: f += w * d
        flux[i] = f if tot[i] > peak - 40 else 0.0
    # adaptive threshold: local mean over +-0.4 s * 1.4 + global floor
    W = 40
    srt = sorted(flux); floor = srt[int(len(srt) * 0.6)] if srt else 0
    pre = [0.0]
    for v in flux: pre.append(pre[-1] + v)
    onsets = []
    last = -999
    for i in range(1, n - 1):
        a, b = max(0, i - W), min(n, i + W)
        thr = 1.4 * (pre[b] - pre[a]) / (b - a) + floor + 3.0
        if flux[i] > thr and flux[i] >= flux[i - 1] and flux[i] >= flux[i + 1] and i - last >= 9:
            # strength from the note's loudness right after the onset
            loud = max(tot[i:i + 5])
            amp = min(1.0, max(0.45, (loud - (peak - 30)) / 30))
            onsets.append((i, amp)); last = i
    if not onsets and n:   # one smooth tone (e.g. Ding): one pulse where the sound starts
        onsets.append((next(i for i in range(n) if tot[i] > peak - 20), 1.0))
    # sustain layer: smoothed loudness, only loud sustained parts, kept light
    sus = []
    acc = tot[0] if tot else -90
    for v in tot:
        acc += (v - acc) * 0.15
        sus.append(0.28 * min(1.0, max(0.0, (acc - (peak - 9)) / 9)))
    return n, onsets, sus

def render(n, onsets, sus):
    total = n * RATE // 100
    env = [0.0] * total
    spf = RATE // 100
    for i in range(total):
        env[i] = sus[min(n - 1, i // spf)]
    att, hold, tau, cut = int(0.004 * RATE), int(0.020 * RATE), 0.030 * RATE, int(0.110 * RATE)
    for fi, amp in onsets:
        s0 = fi * spf
        for k in range(cut):
            j = s0 + k
            if j >= total: break
            if k < att: g = k / att
            elif k < att + hold: g = 1.0
            else: g = math.exp(-(k - att - hold) / tau)
            v = amp * g
            if v > env[j]: env[j] = v
    out = bytearray(total)
    w = 2 * math.pi * F0 / RATE
    for i in range(total):
        out[i] = int(round(127 * env[i] * math.sin(w * i))) & 0xff
    return out

def main():
    entries = {}
    for sub in ('ringtones', 'notifications', 'alarms'):
        for fn in sorted(os.listdir(os.path.join(AUD, sub))):
            if not fn.endswith('.ogg'): continue
            title = re.sub(r'[^A-Za-z0-9]', ' ', fn[:-4]).strip()
            title = re.sub(r'\s+', ' ', title)
            vid = KEY.get(title.lower())
            if vid is None:
                print('  no vivo id:', sub, fn); continue
            n, onsets, sus = envelope(os.path.join(AUD, sub, fn))
            data = render(n, onsets, sus)
            eid = BASE + vid
            p = os.path.join(OUTD, 'effect_%d.bin' % eid)
            open(p + '.new', 'wb').write(data); os.replace(p + '.new', p)
            entries[eid] = ODM_PATH % eid
            act = sum(1 for b in data[::8] if b not in (0, 1, 255)) / max(1, len(data) // 8)
            print('%-5d %-32s %6.1fs onsets=%-4d bytes=%-7d active=%.0f%%' %
                  (vid, sub + '/' + fn, n / 100, len(onsets), len(data), act * 100))
    j = json.load(open(JSON))
    defs = [e for e in j['9999']['def_style'] if not (BASE + 300 <= e['effect_id'] < BASE + 600)]
    for eid in sorted(entries):
        defs.append({'effect_file': entries[eid], 'effect_id': eid, 'play_rate_hz': RATE})
    j['9999']['def_style'] = defs
    open(JSON + '.new', 'w').write(json.dumps(j, indent=3) + '\n'); os.replace(JSON + '.new', JSON)
    print('tracks', len(entries), 'json def_style', len(defs))

main()
