#!/usr/bin/env python3
"""OS6 round 30 for OS7: VivoAlgoServiceContentProvider.waitNativeAlgoInfo() -> return-void.
The native algo info comes from vivo camera3rd HIDL HALs that cannot exist on OnePlus vendor; the
provider waits 60 s on every query and then System.exit()s, ANRing every camera client."""
import argparse, os, re, shutil, sys, tempfile, zipfile
sys.path.insert(0, str(__import__('pathlib').Path(__file__).resolve().parents[2] / 'common'))
import patch_nightpearl_aod as np  # noqa
ap = argparse.ArgumentParser(); ap.add_argument("--apk"); ap.add_argument("--out"); ap.add_argument("--tools"); a = ap.parse_args()
bak, sma = np._jars(a.tools); work = tempfile.mkdtemp(prefix="v3a-")
try:
    z = zipfile.ZipFile(a.apk)
    tg = [n for n in z.namelist() if re.fullmatch(r"classes\d*\.dex", n) and b"waitNativeAlgoInfo" in z.read(n)]
    if len(tg) != 1: sys.exit("waitNativeAlgoInfo in %r" % tg)
    tg = tg[0]; dp = os.path.join(work, tg); open(dp, "wb").write(z.read(tg)); z.close()
    src = os.path.join(work, "s"); np.baksmali(bak, dp, src)
    hits = []
    for d, _, fs in os.walk(src):
        for f in fs:
            p = os.path.join(d, f); t = open(p, encoding="utf-8").read()
            for m in re.finditer(r"^\.method (private |public |protected )?(final )?waitNativeAlgoInfo\(\)V\n.*?^\.end method", t, re.S | re.M):
                hits.append((p, m.start(), m.end(), m.group(0)))
    if len(hits) != 1: sys.exit("expected 1 waitNativeAlgoInfo()V, got %d" % len(hits))
    p, s, e, body = hits[0]
    if "System;->exit" not in body: sys.exit("method body does not look like the 60 s wait")
    hdr = body.split("\n", 1)[0]
    new = hdr + "\n    .registers 1\n\n    # OP13 port: native algo info never arrives (no vivo camera3rd HAL)\n    return-void\n.end method"
    t = open(p, encoding="utf-8").read(); open(p, "w", encoding="utf-8").write(t[:s] + new + t[e:])
    print("[*] patched", os.path.relpath(p, src), hdr)
    nd = os.path.join(work, "p.dex"); np.smali(sma, src, nd)
    np.repack(a.apk, tg, open(nd, "rb").read(), a.out)
    sig = np.extract_sigblock(a.apk)
    if sig: np.splice_sigblock(a.out, sig)
    with zipfile.ZipFile(a.out) as z: assert z.testzip() is None
    print("[OK]", a.out)
finally:
    shutil.rmtree(work, ignore_errors=True)
