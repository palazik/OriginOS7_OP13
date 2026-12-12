#!/usr/bin/env python3
"""Developer options "Show refresh rate" -> real panel refresh rate (OnePlus 13 port).

Stock, the toggle (ShowRefreshRatePreferenceController) enables SurfaceFlinger's overlay with
binder code 1034. That overlay shows the display mode (120/90/60) only, so on the OP13 panel it
can never show the LTPO idle rate (1-30 Hz). OnePlus's composer has no refresh-rate debug
callback, so SurfaceFlinger can't be fed the real rate either.

This rewrites the controller's two methods:
    writeShowRefreshRateSetting(boolean on) -> Settings.Global.putInt("port_refresh_overlay", on)
    updateShowRefreshRateSetting()          -> checked = Settings.Global.getInt(..., 0) != 0
port_ltpo.sh (root) watches that setting, turns on the panel TE counter
(/sys/kernel/oplus_display/test_te) and starts com.port.refreshrate/.OverlayService, which shows it.

usage: patch_settings_refreshrate.py --apk Settings.apk --out Settings.new.apk --tools APKEditor.jar
"""
import argparse, os, re, shutil, sys, tempfile, zipfile

sys.path.insert(0, str(__import__('pathlib').Path(__file__).resolve().parents[2] / 'common'))
import patch_nightpearl_aod as np  # noqa: E402

CLS = "com/android/settings/development/ShowRefreshRatePreferenceController"
KEY = "port_refresh_overlay"
CTX = "Lcom/android/settingslib/core/c;->mContext:Landroid/content/Context;"
PREF = "Lcom/android/settings/settingslib/development/DeveloperOptionsPreferenceController;->mPreference:Landroidx/preference/Preference;"
C = "L" + CLS + ";"

UPDATE = """.method public updateShowRefreshRateSetting()V
    .registers 4
    # OP13 port: state lives in Settings.Global %(key)s (see port_ltpo.sh)
    iget-object v0, p0, %(ctx)s
    invoke-virtual {v0}, Landroid/content/Context;->getContentResolver()Landroid/content/ContentResolver;
    move-result-object v0
    const-string v1, "%(key)s"
    const/4 v2, 0x0
    invoke-static {v0, v1, v2}, Landroid/provider/Settings$Global;->getInt(Landroid/content/ContentResolver;Ljava/lang/String;I)I
    move-result v0
    if-eqz v0, :off
    const/4 v2, 0x1
    :off
    iget-object v0, p0, %(pref)s
    if-eqz v0, :done
    check-cast v0, Landroidx/preference/TwoStatePreference;
    invoke-virtual {v0, v2}, Landroidx/preference/TwoStatePreference;->setChecked(Z)V
    :done
    return-void
.end method""" % {"key": KEY, "ctx": CTX, "pref": PREF}

WRITE = """.method public writeShowRefreshRateSetting(Z)V
    .registers 4
    # OP13 port: real panel rate overlay instead of SurfaceFlinger's mode overlay
    iget-object v0, p0, %(ctx)s
    invoke-virtual {v0}, Landroid/content/Context;->getContentResolver()Landroid/content/ContentResolver;
    move-result-object v0
    const-string v1, "%(key)s"
    invoke-static {v0, v1, p1}, Landroid/provider/Settings$Global;->putInt(Landroid/content/ContentResolver;Ljava/lang/String;I)Z
    invoke-virtual {p0}, %(c)s->updateShowRefreshRateSetting()V
    return-void
.end method""" % {"key": KEY, "ctx": CTX, "c": C}


def replace_method(t, name, new):
    pat = re.compile(r"^\.method public %s\([^\n]*\n.*?^\.end method" % re.escape(name), re.S | re.M)
    hits = pat.findall(t)
    if len(hits) != 1:
        sys.exit("expected 1 method %s, found %d" % (name, len(hits)))
    return pat.sub(lambda m: new, t)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apk", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--tools", required=True)
    a = ap.parse_args()
    bak_jar, sma_jar = np._jars(a.tools)
    work = tempfile.mkdtemp(prefix="refreshrate-")
    try:
        z = zipfile.ZipFile(a.apk)
        dexes = sorted(n for n in z.namelist() if re.fullmatch(r"classes\d*\.dex", n))
        want = ("L%s;" % CLS).encode()
        target = [n for n in dexes if want in z.read(n) and b"writeShowRefreshRateSetting" in z.read(n)]
        if len(target) != 1:
            sys.exit("expected the controller in exactly one dex, got %r" % target)
        target = target[0]
        dexpath = os.path.join(work, target)
        open(dexpath, "wb").write(z.read(target))
        z.close()
        print("[*] controller lives in", target)
        src = os.path.join(work, "smali")
        np.baksmali(bak_jar, dexpath, src)
        path = os.path.join(src, CLS + ".smali")
        t = open(path, encoding="utf-8").read()
        if KEY in t:
            sys.exit("already patched")
        t = replace_method(t, "updateShowRefreshRateSetting", UPDATE)
        t = replace_method(t, "writeShowRefreshRateSetting", WRITE)
        open(path, "w", encoding="utf-8").write(t)
        newdex = os.path.join(work, "patched.dex")
        np.smali(sma_jar, src, newdex)
        np.repack(a.apk, target, open(newdex, "rb").read(), a.out)
        sig = np.extract_sigblock(a.apk)
        if sig:
            print("[*] restoring original APK Signing Block (%d bytes)" % len(sig))
            np.splice_sigblock(a.out, sig)
        with zipfile.ZipFile(a.out) as z:
            if z.testzip():
                sys.exit("output zip corrupt")
            assert KEY.encode() in z.read(target)
        print("[OK] wrote", a.out)
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
