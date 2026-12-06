#!/usr/bin/env python3
"""AIEngine (com.vivo.aiengine:persona): vs.g.n(String) reads an asset through
gd0.e.a(), which decrypts it with vivo's SecurityKeyCipher. Without vivo's key service that
returns null and `new InputStreamReader(null)` throws NPE inside a static initializer
(ExceptionInInitializerError -> process crash). Turn a null stream into an IOException, which
the method's own handler already catches (cleanup + return of the list built so far)."""
import argparse, os, re, shutil, sys, tempfile, zipfile
sys.path.insert(0, str(__import__('pathlib').Path(__file__).resolve().parents[2] / 'common'))
import patch_nightpearl_aod as np  # noqa
ap = argparse.ArgumentParser(); ap.add_argument("--apk"); ap.add_argument("--out"); ap.add_argument("--tools"); a = ap.parse_args()
bak, sma = np._jars(a.tools); work = tempfile.mkdtemp(prefix="aie-")
ANCHOR = "    invoke-static {p0}, Lgd0/e;->a(Ljava/io/InputStream;)Ljava/io/InputStream;\n\n    move-result-object p0\n"
INJECT = ("\n    # OP13 port: vivo seckey decryption unavailable -> null stream; take the IOException path\n"
          "    if-nez p0, :op13_stream_ok\n    new-instance v5, Ljava/io/IOException;\n"
          "    invoke-direct {v5}, Ljava/io/IOException;-><init>()V\n    throw v5\n    :op13_stream_ok\n")
try:
    z = zipfile.ZipFile(a.apk)
    cands = [n for n in z.namelist() if re.fullmatch(r"classes\d*\.dex", n) and b"Lvs/g;" in z.read(n)]
    tg = None
    for n in cands:
        dp = os.path.join(work, n); open(dp, "wb").write(z.read(n))
        s = os.path.join(work, "s_" + n); np.baksmali(bak, dp, s)
        if os.path.exists(os.path.join(s, "vs/g.smali")):
            if tg: sys.exit("vs/g defined in two dexes")
            tg, src = n, s
    z.close()
    if not tg: sys.exit("vs/g not defined in any dex")
    print("[*] vs/g defined in", tg)
    p = os.path.join(src, "vs/g.smali"); t = open(p, encoding="utf-8").read()
    m = re.search(r"^\.method public static n\(Ljava/lang/String;\)Ljava/util/List;\n.*?^\.end method", t, re.S | re.M)
    body = m.group(0)
    if "op13_stream_ok" in body: sys.exit("already patched")
    body2 = re.sub(r"^\s*\.line \d+\n", "", body, flags=re.M)  # anchor robust to .line
    i = body.find("Lgd0/e;->a(Ljava/io/InputStream;)Ljava/io/InputStream;")
    j = body.find("move-result-object p0", i); assert i > 0 and j > i
    j = body.find("\n", j) + 1
    nb = body[:j] + INJECT + body[j:]
    assert ".catch Ljava/io/IOException; {:try_start_19" in nb  # inject sits inside the IOException-guarded range
    open(p, "w", encoding="utf-8").write(t[:m.start()] + nb + t[m.end():])
    nd = os.path.join(work, "p.dex"); np.smali(sma, src, nd)
    np.repack(a.apk, tg, open(nd, "rb").read(), a.out)
    sig = np.extract_sigblock(a.apk)
    if sig: np.splice_sigblock(a.out, sig)
    with zipfile.ZipFile(a.out) as z: assert z.testzip() is None
    print("[OK] patched vs.g.n in", tg, "->", a.out)
finally:
    shutil.rmtree(work, ignore_errors=True)
