#!/usr/bin/env python3
"""Stop vivo Settings crashing on configuration change (dark mode, rotation, font...).

com.spacesystem.materialsdk.Material registers a ComponentCallbacks (Material$e)
unconditionally (Material.x), but only creates its Scene objects (Material.a/.b)
in Material.t, which runs only when OriginUI "AIOS" is enabled
(vivo.software.originui.feature/feature_version >= 17.x). On the port that
feature is absent, so Material.a stays null and Material.w(Z) -> a.b() throws an
NPE in both com.android.settings and :SettingsExProvider.

Inserted at the top of Material.w(Z)V:
    if (Material.a == null) return;
"""
import argparse, os, re, shutil, sys, tempfile, zipfile
sys.path.insert(0, str(__import__('pathlib').Path(__file__).resolve().parents[2] / 'common'))
import patch_nightpearl_aod as np  # noqa: E402

CLS = "Lcom/spacesystem/materialsdk/Material;"
FIELD = CLS + "->a:Lcom/spacesystem/materialsdk/Scene;"
INJECT = """
    # --- OP13 port: Material never initialised (AIOS off) -> nothing to refresh
    sget-object v0, %s
    if-nez v0, :op13_material_ok
    return-void
    :op13_material_ok
    # --- end OP13 port
""" % FIELD


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apk", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--tools", required=True)
    a = ap.parse_args()
    bak, sma = np._jars(a.tools)
    work = tempfile.mkdtemp(prefix="matnpe-")
    try:
        z = zipfile.ZipFile(a.apk)
        dexes = [n for n in z.namelist() if re.fullmatch(r"classes\d*\.dex", n)]
        tgt = [n for n in dexes if b"Material.registerUiModeChangeListener()" in z.read(n)]
        if len(tgt) != 1:
            sys.exit("expected Material in exactly one dex, got %r" % tgt)
        tgt = tgt[0]; dp = os.path.join(work, tgt)
        open(dp, "wb").write(z.read(tgt)); z.close()
        print("[*] Material lives in", tgt)
        src = os.path.join(work, "smali"); np.baksmali(bak, dp, src)
        p = os.path.join(src, "com/spacesystem/materialsdk/Material.smali")
        t = open(p, encoding="utf-8").read()
        m = re.search(r"^\.method public static w\(Z\)V\n.*?^\.end method", t, re.S | re.M)
        if not m:
            sys.exit("Material.w(Z)V not found")
        body = m.group(0)
        if "op13_material_ok" in body:
            sys.exit("already patched")
        if "Lcom/spacesystem/materialsdk/Scene;->b()" not in body:
            sys.exit("Material.w does not look like the UI-mode refresh; refusing")
        loc = re.search(r"^\s*\.(locals|registers) (\d+)\s*$", body, re.M)
        n = int(loc.group(2)) - (1 if loc.group(1) == "registers" else 0)
        if n < 1:
            sys.exit("no free local register")
        nb = body[:loc.end()] + "\n" + INJECT + body[loc.end():]
        open(p, "w", encoding="utf-8").write(t[:m.start()] + nb + t[m.end():])
        nd = os.path.join(work, "patched.dex"); np.smali(sma, src, nd)
        np.repack(a.apk, tgt, open(nd, "rb").read(), a.out)
        sig = np.extract_sigblock(a.apk)
        if sig:
            np.splice_sigblock(a.out, sig)
        with zipfile.ZipFile(a.out) as z:
            assert z.testzip() is None
        print("[OK] wrote", a.out)
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
