#!/usr/bin/env python3
"""Make vivo Settings show a fixed processor name, taken from a system property.

vivo Settings builds the "Processor" line in one method (eg.r.A in this build):
    <max GHz> " GHz " <FtCpuInfo.getCpuModel()> " " <core count>
Every piece of it comes from vivo-only kernel nodes (/sys/cpu_info/*,
/sys/devices/soc1/*) that a non-vivo kernel does not have, so on the OnePlus 13
it renders as "null GHz Snapdragon null ...".

This inserts, at the top of that method:
    String s = SystemProperties.get("ro.port.cpu_display_name");
    if (!TextUtils.isEmpty(s)) return s;
so the original vivo logic still runs when the property is unset.

The method is located by content, not by its obfuscated name: the method whose
body calls both FtCpuInfo.getCpuModel and FtCpuInfo.getDisplayMaxCpuRate.

Repack and signing-block handling are reused from the OriginOS 6 AOD patcher:
the original APK Signing Block is kept byte for byte (system-partition APKs are
scanned without signature verification; certificates come from that block).
"""
import argparse, os, re, shutil, sys, tempfile, zipfile

sys.path.insert(0, str(__import__('pathlib').Path(__file__).resolve().parents[2] / 'common'))
import patch_nightpearl_aod as np  # noqa: E402

PROP = "ro.port.cpu_display_name"
MARK1 = "Landroid/util/FtCpuInfo;->getCpuModel(Landroid/content/Context;)Ljava/lang/String;"
MARK2 = "Landroid/util/FtCpuInfo;->getDisplayMaxCpuRate()Ljava/lang/String;"
INJECT = """
    # --- OP13 port: processor name from %(prop)s (empty -> vivo's own logic)
    const-string v0, "%(prop)s"
    invoke-static {v0}, Landroid/os/SystemProperties;->get(Ljava/lang/String;)Ljava/lang/String;
    move-result-object v0
    invoke-static {v0}, Landroid/text/TextUtils;->isEmpty(Ljava/lang/CharSequence;)Z
    move-result v1
    if-nez v1, :op13_cpuname_orig
    return-object v0
    :op13_cpuname_orig
    # --- end OP13 port
""" % {"prop": PROP}


def find_methods(root):
    hits = []
    for dp, _, fs in os.walk(root):
        for fn in fs:
            if not fn.endswith(".smali"):
                continue
            p = os.path.join(dp, fn)
            t = open(p, encoding="utf-8").read()
            if MARK1 not in t or MARK2 not in t:
                continue
            for m in re.finditer(r"^\.method [^\n]*\)Ljava/lang/String;\n.*?^\.end method", t, re.S | re.M):
                if MARK1 in m.group(0) and MARK2 in m.group(0):
                    hits.append((p, m.start(), m.end()))
    return hits


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apk", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--tools", required=True)
    a = ap.parse_args()
    bak_jar, sma_jar = np._jars(a.tools)
    work = tempfile.mkdtemp(prefix="cpuname-")
    try:
        z = zipfile.ZipFile(a.apk)
        dexes = sorted(n for n in z.namelist() if re.fullmatch(r"classes\d*\.dex", n))
        target = [n for n in dexes if b"getDisplayMaxCpuRate" in z.read(n)
                  and b"Landroid/util/FtCpuInfo;" in z.read(n)]
        if len(target) != 1:
            sys.exit("expected the FtCpuInfo caller in exactly one dex, got %r" % target)
        target = target[0]
        dexpath = os.path.join(work, target)
        open(dexpath, "wb").write(z.read(target))
        z.close()
        print("[*] FtCpuInfo caller lives in", target)
        src = os.path.join(work, "smali")
        print("[*] baksmali ...")
        np.baksmali(bak_jar, dexpath, src)
        hits = find_methods(src)
        if len(hits) != 1:
            sys.exit("expected exactly 1 processor-info method, found %d: %r" % (len(hits), hits))
        path, s, e = hits[0]
        t = open(path, encoding="utf-8").read()
        body = t[s:e]
        if PROP in body:
            sys.exit("already patched")
        m = re.match(r"(\.method [^\n]*\n)", body)
        header = m.group(1)
        if " static " in header:
            sys.exit("unexpected static method")
        loc = re.search(r"^\s*\.(locals|registers) (\d+)\s*$", body, re.M)
        n = int(loc.group(2)) - (1 if loc.group(1) == "registers" else 0)  # minus p0
        if n < 2:
            sys.exit("method has fewer than 2 locals")
        # insert right after the .locals/.registers line (before .param/.line is fine too)
        ins_at = loc.end()
        new_body = body[:ins_at] + "\n" + INJECT + body[ins_at:]
        open(path, "w", encoding="utf-8").write(t[:s] + new_body + t[e:])
        print("[*] patched %s : %s" % (os.path.relpath(path, src), header.strip()))
        newdex = os.path.join(work, "patched.dex")
        print("[*] smali ...")
        np.smali(sma_jar, src, newdex)
        print("[*] repacking ...")
        np.repack(a.apk, target, open(newdex, "rb").read(), a.out)
        sig = np.extract_sigblock(a.apk)
        if sig:
            print("[*] restoring original APK Signing Block (%d bytes)" % len(sig))
            np.splice_sigblock(a.out, sig)
        with zipfile.ZipFile(a.out) as z:
            bad = z.testzip()
            if bad:
                sys.exit("output zip corrupt at %s" % bad)
            assert PROP.encode() in z.read(target)
        print("[OK] wrote", a.out)
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
