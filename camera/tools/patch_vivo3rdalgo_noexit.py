#!/usr/bin/env python3
"""OS7 round 11c: VivoAlgoServiceContentProvider.loadAllAlgoInfoFromNative() - no 30 s stall, no exit.

The camera app's first ContentResolver.query() into com.vivo.vivo3rdalgoservice (queryAlgoVersion,
called from CameraActivity.onCreate on the MAIN thread) finds an empty algo list and calls
loadAllAlgoInfoFromNative(). That asks the native VAS stack for "QueryAlgoInfo;", which can never
answer on OnePlus vendor (no vivo camera3rd/VCF HAL), then:
    3 tries, Thread.sleep(10000) between each, then System.exit(0)
so the camera's main thread blocks 30 s, the service dies, gets restarted, and the cycle repeats
(camera frozen on its splash screen, ANR on KILL_CAMERA_PROCESS).

Patch (same method, located by content):
    const-wide/16 vX, 0x2710   ->  const-wide/16 vX, 0x0      (sleep(0): 3 instant tries)
    invoke-static {vN}, System.exit(I)V   ->  return-void      (keep running with an empty list)
Applies on top of patch_vivo3rdalgo_wait.py (waitNativeAlgoInfo -> return-void).
The original APK Signing Block is kept byte for byte (same as every other OS7 APK patch).
"""
import argparse, os, re, shutil, sys, tempfile, zipfile
sys.path.insert(0, str(__import__('pathlib').Path(__file__).resolve().parents[2] / 'common'))
import patch_nightpearl_aod as np  # noqa

MARK = '"get algo info from native failed, waiting for retry "'

ap = argparse.ArgumentParser(); ap.add_argument("--apk", required=True); ap.add_argument("--out", required=True)
ap.add_argument("--tools", required=True); a = ap.parse_args()
bak, sma = np._jars(a.tools); work = tempfile.mkdtemp(prefix="v3a2-")
try:
    z = zipfile.ZipFile(a.apk)
    tg = [n for n in z.namelist() if re.fullmatch(r"classes\d*\.dex", n) and b"loadAllAlgoInfoFromNative" in z.read(n)]
    if len(tg) != 1: sys.exit("loadAllAlgoInfoFromNative in %r" % tg)
    tg = tg[0]; dp = os.path.join(work, tg); open(dp, "wb").write(z.read(tg)); z.close()
    src = os.path.join(work, "s"); np.baksmali(bak, dp, src)
    hits = []
    for d, _, fs in os.walk(src):
        for f in fs:
            p = os.path.join(d, f); t = open(p, encoding="utf-8").read()
            for m in re.finditer(r"^\.method [^\n]*loadAllAlgoInfoFromNative\(\)V\n.*?^\.end method", t, re.S | re.M):
                hits.append((p, m.start(), m.end(), m.group(0)))
    if len(hits) != 1: sys.exit("expected 1 loadAllAlgoInfoFromNative()V, got %d" % len(hits))
    p, s, e, body = hits[0]
    if MARK not in body: sys.exit("method body does not contain the retry loop")
    sl = re.findall(r"^(\s*)const-wide/16 (v\d+), 0x2710$", body, re.M)
    ex = re.findall(r"^\s*invoke-static \{v\d+\}, Ljava/lang/System;->exit\(I\)V$", body, re.M)
    if len(sl) != 1 or len(ex) != 1: sys.exit("expected 1 sleep const and 1 exit, got %d/%d" % (len(sl), len(ex)))
    nb = re.sub(r"^(\s*)const-wide/16 (v\d+), 0x2710$",
                r"\1# OP13 port: was 10 s between retries\n\1const-wide/16 \2, 0x0", body, flags=re.M)
    nb = re.sub(r"^(\s*)invoke-static \{v\d+\}, Ljava/lang/System;->exit\(I\)V$",
                r"\1# OP13 port: was System.exit(0) - no vivo algo HAL here, keep serving an empty list\n\1return-void",
                nb, flags=re.M)
    t = open(p, encoding="utf-8").read(); open(p, "w", encoding="utf-8").write(t[:s] + nb + t[e:])
    print("[*] patched", os.path.relpath(p, src))
    nd = os.path.join(work, "p.dex"); np.smali(sma, src, nd)
    np.repack(a.apk, tg, open(nd, "rb").read(), a.out)
    sig = np.extract_sigblock(a.apk)
    if not sig: sys.exit("source APK has no signing block")
    np.splice_sigblock(a.out, sig)
    with zipfile.ZipFile(a.out) as z: assert z.testzip() is None
    print("[OK]", a.out)
finally:
    shutil.rmtree(work, ignore_errors=True)
