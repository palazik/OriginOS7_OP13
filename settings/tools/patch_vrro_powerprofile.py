#!/usr/bin/env python3
"""vendor/overlay/VivoFrameworksResRRO.apk (android.overlay.vrro, static RRO on 'android', vivo-signed):
replace res/xml/power_profile.xml with OnePlus 13's own power profile (odm/etc/power_profile/
power_profile.xml: battery.capacity 6000 + OP13 current numbers). Round 14c.

vivo's PowerProfile (framework) reads battery.capacity<ro.vivo.product.model>, then
battery.capacity; the vivo RRO carried the X300 Ultra profile with 5000 -> About phone showed
5000 mAh and battery stats used vivo's currents. Everything else in the APK (resources.arsc,
manifest, signing files, signing block) is kept byte-for-byte; only that one entry is replaced
with the same XML compiled by aapt2 (apktool b).
usage: patch_vrro_powerprofile.py <orig.apk> <op_power_profile.xml> <out.apk>"""
import os, shutil, subprocess, sys, tempfile, zipfile, importlib.util
spec = importlib.util.spec_from_file_location(
    'np', str(__import__('pathlib').Path(__file__).resolve().parents[2] / 'common' / 'patch_nightpearl_aod.py'))
np = importlib.util.module_from_spec(spec); spec.loader.exec_module(np)
APKTOOL = __import__('os').environ.get('APKTOOL', 'apktool.jar')
ENTRY = 'res/xml/power_profile.xml'

def main(src, xml, out):
    work = tempfile.mkdtemp()
    dec = os.path.join(work, 'd')
    subprocess.run(['java', '-jar', APKTOOL, 'd', '-f', '-o', dec, src], check=True, capture_output=True)
    shutil.copy(xml, os.path.join(dec, ENTRY))
    built = os.path.join(work, 'b.apk')
    subprocess.run(['java', '-jar', APKTOOL, 'b', '-o', built, dec], check=True, capture_output=True)
    newxml = zipfile.ZipFile(built).read(ENTRY)
    z = zipfile.ZipFile(src)
    sig = np.extract_sigblock(src)
    zout = zipfile.ZipFile(out, 'w')
    for info in z.infolist():
        data = newxml if info.filename == ENTRY else z.read(info)
        ni = zipfile.ZipInfo(info.filename, date_time=info.date_time)
        for a in ('compress_type', 'external_attr', 'internal_attr', 'create_system', 'create_version', 'extract_version'):
            setattr(ni, a, getattr(info, a))
        ni.flag_bits = info.flag_bits & ~0x08
        if info.compress_type == zipfile.ZIP_STORED:
            ni.extra = np.align_extra(zout.fp.tell() + 30 + len(ni.filename.encode()))
        zout.writestr(ni, data)
    zout.close()
    if sig: np.splice_sigblock(out, sig)
    shutil.rmtree(work)
    print('replaced', ENTRY, len(newxml), 'bytes | signing block', 'kept' if sig else 'ABSENT')

if __name__ == '__main__':
    main(*sys.argv[1:4])
