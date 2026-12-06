#!/usr/bin/env python3
"""Full-screen AOD brightness step: SystemUIPlugin FullAodDynamicStatusRepoImpl.updateFullAodBrightness
passes its nit target through com.vivo.port.AodNit.map() (tools/aodnit_smali, new classesN.dex).
APK entries rewritten, original APK Signing Block spliced back."""
import os, re, shutil, subprocess, sys, tempfile, zipfile, importlib.util
spec = importlib.util.spec_from_file_location(
    'np', str(__import__('pathlib').Path(__file__).resolve().parents[2] / 'common' / 'patch_nightpearl_aod.py'))
np = importlib.util.module_from_spec(spec); spec.loader.exec_module(np)
CP = __import__('os').environ.get('SMALI_JARS', 'jars') + '/*'
HERE = os.path.dirname(os.path.abspath(__file__))
def java(*a): subprocess.run(['java', '-cp', CP] + list(a), check=True)
CLS = 'com/vivo/systemuiplugin/keyguard/aod/data/fullaod/FullAodDynamicStatusRepoImpl.smali'
OLD = '''    new-instance v0, Lcom/vivo/systemuiplugin/keyguard/aod/data/fullaod/FullAodBrightnessEntity;
'''
NEW = '''    invoke-static {v2, p3}, Lcom/vivo/port/AodNit;->map(FZ)F
    move-result v2
''' + OLD

CLS2 = 'com/vivo/systemuiplugin/keyguard/aod/data/fullaod/FullAodBrightnessUtilsKt.smali'
OLD2 = '''.method public static final brightnessNitToLevel(F)I
    .registers 4
'''
NEW2 = OLD2 + '''
    invoke-static {p0}, Lcom/vivo/port/AodNit;->setNit(F)V
'''

def main(src, out):
    work = tempfile.mkdtemp(prefix='aodnit_')
    z = zipfile.ZipFile(src); names = z.namelist()
    dexes = sorted(n for n in names if re.fullmatch(r'classes\d*\.dex', n))
    newdex = 'classes%d.dex' % (len(dexes) + 1)
    target = None
    for d in dexes:
        dd = os.path.join(work, d); open(dd, 'wb').write(z.read(d))
        sd = os.path.join(work, d + '.d')
        java('com.android.tools.smali.baksmali.Main', 'd', '-o', sd, dd)
        if os.path.exists(os.path.join(sd, CLS)):
            target = (d, sd); break
    assert target, 'class not found'
    d, sd = target
    f = os.path.join(sd, CLS); t = open(f).read()
    assert 'AodNit' not in t and t.count(OLD) == 1 and 'brightnessLevelToNit level=' in t
    open(f, 'w').write(t.replace(OLD, NEW))
    f2 = os.path.join(sd, CLS2); t2 = open(f2).read()
    assert t2.count(OLD2) == 1
    open(f2, 'w').write(t2.replace(OLD2, NEW2))
    java('com.android.tools.smali.smali.Main', 'a', '-a', '28', '-o', os.path.join(work, 'n.dex'), sd)
    java('com.android.tools.smali.smali.Main', 'a', '-a', '28', '-o', os.path.join(work, newdex), os.path.join(HERE, 'aodnit_smali'))
    repl = {d: open(os.path.join(work, 'n.dex'), 'rb').read()}
    sig = np.extract_sigblock(src)
    zout = zipfile.ZipFile(out, 'w')
    for info in z.infolist():
        data = repl.get(info.filename) or z.read(info)
        ni = zipfile.ZipInfo(info.filename, date_time=info.date_time)
        for a in ('compress_type', 'external_attr', 'internal_attr', 'create_system', 'create_version', 'extract_version'):
            setattr(ni, a, getattr(info, a))
        ni.flag_bits = info.flag_bits & ~0x08
        if info.compress_type == zipfile.ZIP_STORED:
            ni.extra = np.align_extra(zout.fp.tell() + 30 + len(ni.filename.encode()))
        zout.writestr(ni, data)
    ref = z.getinfo(d)
    ni = zipfile.ZipInfo(newdex, date_time=ref.date_time)
    for a in ('compress_type', 'external_attr', 'create_system', 'create_version', 'extract_version'):
        setattr(ni, a, getattr(ref, a))
    if ni.compress_type == zipfile.ZIP_STORED:
        ni.extra = np.align_extra(zout.fp.tell() + 30 + len(newdex.encode()))
    zout.writestr(ni, open(os.path.join(work, newdex), 'rb').read())
    zout.close()
    if sig: np.splice_sigblock(out, sig)
    print('patched', d, 'added', newdex, '| signing block', 'kept' if sig else 'ABSENT')
    shutil.rmtree(work)

if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
