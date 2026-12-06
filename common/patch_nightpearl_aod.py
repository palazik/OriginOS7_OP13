#!/usr/bin/env python3
"""
Unhide the OriginOS full screen AOD toggle on a non-vivo device.

NightPearlUI decides whether to show the "aod_type_select" preference (the
partial / full-screen AOD picker) from a field that is set by reading the vivo
panel-driver node /sys/lcm/aod_disp_info. Devices that are not vivo have no
/sys/lcm at all, and sysfs refuses mkdir, so the node cannot be created from
userspace. This script repoints that ONE read at a normal file you ship in the
ROM instead.

It does not force full screen AOD on. It only makes the toggle appear.

Usage:
    python3 patch_nightpearl_aod.py \
        --apk  /path/to/NightPearlUI.apk \
        --out  /path/to/NightPearlUI-patched.apk \
        --tools /path/to/APKEditor.jar

    --tools may be APKEditor.jar, or a directory holding baksmali*.jar and
    smali*.jar, or "baksmali.jar,smali.jar".

    --path  overrides the replacement path (default /system/etc/aod_disp_info).
            Whatever you choose must be world-readable and labelled so an app
            can read it; /system/etc is both, which is why it is the default.

Requires: python3, java.  Credit: palaziks
"""

import argparse, glob, os, shutil, struct, subprocess, sys, tempfile, zipfile

OLD_PATH   = "/sys/lcm/aod_disp_info"
MARKER     = '"support_full_screen=1"'    # only the gate method contains this
SIG_MAGIC  = b"APK Sig Block 42"


# ----------------------------------------------------------------- tool plumbing

def _jars(spec):
    if os.path.isdir(spec):
        bak = glob.glob(os.path.join(spec, "baksmali*.jar"))
        sma = glob.glob(os.path.join(spec, "smali*.jar"))
        sma = [j for j in sma if "baksmali" not in os.path.basename(j)]
        if not bak or not sma:
            sys.exit(f"--tools dir {spec} needs baksmali*.jar and smali*.jar")
        return bak[0], sma[0]
    if "," in spec:
        a, b = spec.split(",", 1)
        return a.strip(), b.strip()
    return spec, spec          # one fat jar, e.g. APKEditor.jar


def _try(cmds):
    last = None
    for cmd in cmds:
        p = subprocess.run(cmd, capture_output=True, text=True)
        if p.returncode == 0:
            return
        last = (cmd, p.stdout, p.stderr)
        # a real tool error (not "class not found") should stop us guessing
        if "ClassNotFoundException" not in p.stderr and "Could not find or load" not in p.stderr:
            break
    cmd, out, err = last
    sys.exit("command failed:\n  " + " ".join(cmd) + "\n" + out + err)


def baksmali(jar, dex, outdir):
    _try([
        ["java", "-cp", jar, "org.jf.baksmali.Main", "d", "-o", outdir, dex],
        ["java", "-cp", jar, "com.android.tools.smali.baksmali.Main", "d", "-o", outdir, dex],
        ["java", "-jar", jar, "d", "-o", outdir, dex],
    ])


def smali(jar, srcdir, outdex):
    _try([
        ["java", "-cp", jar, "org.jf.smali.Main", "a", "-o", outdex, srcdir],
        ["java", "-cp", jar, "com.android.tools.smali.smali.Main", "a", "-o", outdex, srcdir],
        ["java", "-jar", jar, "a", "-o", outdex, srcdir],
    ])


# ----------------------------------------------------------------- the patch

def find_gate(smali_root, old_path):
    """Return [(file, line_index)] for the gate read only.

    Several places touch /sys/lcm/aod_disp_info; most of them WRITE to it
    (FileOutputStream) and must be left alone. The one we want is the read in
    the feature-detect constructor, identified by "support_full_screen=1"
    appearing in the same method.
    """
    needle = '"%s"' % old_path
    hits, skipped = [], []
    for dirpath, _, files in os.walk(smali_root):
        for fn in sorted(files):
            if not fn.endswith(".smali"):
                continue
            p = os.path.join(dirpath, fn)
            L = open(p, encoding="utf-8").read().split("\n")
            for i, line in enumerate(L):
                if needle not in line or "const-string" not in line:
                    continue
                s = i
                while s > 0 and not L[s].startswith(".method"):
                    s -= 1
                e = i
                while e < len(L) - 1 and not L[e].startswith(".end method"):
                    e += 1
                body = "\n".join(L[s:e + 1])
                rel = os.path.relpath(p, smali_root)
                if MARKER in body and "FileOutputStream" not in body:
                    hits.append((p, i, rel, L[s].strip()))
                else:
                    skipped.append((rel, i + 1, L[s].strip()))
    return hits, skipped


# ----------------------------------------------------------------- zip rebuild

def align_extra(base):
    """Extra-field bytes so the entry's data starts on a 4-byte boundary."""
    need = (-base) % 4
    if need == 0:
        return b""
    need += 4                      # an extra field is at least a 4-byte header
    return struct.pack("<HH", 0xD935, need - 4) + b"\0" * (need - 4)


def repack(src_apk, new_dex_name, new_dex_bytes, out_apk):
    zin = zipfile.ZipFile(src_apk)
    zout = zipfile.ZipFile(out_apk, "w")
    for info in zin.infolist():
        data = new_dex_bytes if info.filename == new_dex_name else zin.read(info)
        ni = zipfile.ZipInfo(info.filename, date_time=info.date_time)
        ni.compress_type   = info.compress_type
        ni.external_attr   = info.external_attr
        ni.internal_attr   = info.internal_attr
        ni.create_system   = info.create_system
        ni.create_version  = info.create_version
        ni.extract_version = info.extract_version
        ni.flag_bits       = info.flag_bits & ~0x08     # no data descriptors
        if info.compress_type == zipfile.ZIP_STORED:
            # stored entries are mmap'd by Android (resources.arsc, .so) and
            # must be 4-byte aligned, so pad the local header's extra field.
            base = zout.fp.tell() + 30 + len(ni.filename.encode("utf-8"))
            ni.extra = align_extra(base)
        zout.writestr(ni, data)
    zout.close()
    zin.close()


def splice_sigblock(apk_path, sigblock):
    """Put the original APK Signing Block back and fix the EOCD offset.

    The block's digests no longer match the rewritten zip, and that is fine:
    APKs on the system partition are scanned with signature verification
    skipped, and the certificates are read straight out of this block. Remove
    the block and the scan fails with NO_CERTIFICATES instead - which is why we
    keep it byte for byte rather than re-signing.
    """
    d = bytearray(open(apk_path, "rb").read())
    eocd = d.rfind(b"PK\x05\x06")
    _, cd_off = struct.unpack_from("<II", d, eocd + 12)
    new = bytearray(d[:cd_off]) + sigblock + d[cd_off:]
    new_eocd = len(new) - (len(d) - eocd)
    struct.pack_into("<I", new, new_eocd + 16, cd_off + len(sigblock))
    _, co = struct.unpack_from("<II", new, new_eocd + 12)
    assert bytes(new[co - 16:co]) == SIG_MAGIC
    assert bytes(new[co:co + 4]) == b"PK\x01\x02"
    open(apk_path, "wb").write(new)


def extract_sigblock(apk):
    d = open(apk, "rb").read()
    eocd = d.rfind(b"PK\x05\x06")
    _, cd_off = struct.unpack_from("<II", d, eocd + 12)
    if bytes(d[cd_off - 16:cd_off]) != SIG_MAGIC:
        return None
    size_end = struct.unpack_from("<Q", d, cd_off - 24)[0]
    start = cd_off - 8 - size_end
    if struct.unpack_from("<Q", d, start)[0] != size_end:
        sys.exit("APK Signing Block is malformed (size mismatch)")
    return d[start:cd_off]


# ----------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apk", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--tools", required=True)
    ap.add_argument("--path", default="/system/etc/aod_disp_info")
    ap.add_argument("--old", default=OLD_PATH)
    a = ap.parse_args()

    if len(a.path) > 255:
        sys.exit("--path is unreasonably long")
    bak_jar, sma_jar = _jars(a.tools)

    work = tempfile.mkdtemp(prefix="npaod-")
    try:
        z = zipfile.ZipFile(a.apk)
        dexnames = sorted(n for n in z.namelist()
                          if n.startswith("classes") and n.endswith(".dex"))
        target = None
        for n in dexnames:
            if a.old.encode() in z.read(n):
                if target:
                    sys.exit("%s appears in more than one dex; patch aborted" % a.old)
                target = n
        z.close()
        if not target:
            sys.exit("%s not found in any classes*.dex - wrong APK, or a build "
                     "that already reads somewhere else" % a.old)
        print("[*] %s lives in %s" % (a.old, target))

        dexpath = os.path.join(work, target)
        with zipfile.ZipFile(a.apk) as z:
            open(dexpath, "wb").write(z.read(target))

        srcdir = os.path.join(work, "smali")
        print("[*] baksmali ...")
        baksmali(bak_jar, dexpath, srcdir)

        hits, skipped = find_gate(srcdir, a.old)
        for rel, ln, meth in skipped:
            print("    leaving alone: %s:%d  (%s)" % (rel, ln, meth[:50]))
        if len(hits) != 1:
            print("[!] expected exactly 1 gate site, found %d" % len(hits))
            for _, i, rel, meth in hits:
                print("      %s:%d  %s" % (rel, i + 1, meth))
            sys.exit("aborting rather than guessing - see README section 7")
        path, idx, rel, meth = hits[0]
        print("[*] gate site: %s:%d" % (rel, idx + 1))
        print("    method:    %s" % meth)

        L = open(path, encoding="utf-8").read().split("\n")
        before = L[idx]
        L[idx] = before.replace('"%s"' % a.old, '"%s"' % a.path)
        assert L[idx] != before
        open(path, "w", encoding="utf-8").write("\n".join(L))
        print("    %s" % before.strip())
        print(" -> %s" % L[idx].strip())

        newdex = os.path.join(work, "patched.dex")
        print("[*] smali ...")
        smali(sma_jar, srcdir, newdex)
        dexbytes = open(newdex, "rb").read()

        print("[*] repacking (4-byte aligning stored entries) ...")
        repack(a.apk, target, dexbytes, a.out)

        sig = extract_sigblock(a.apk)
        if sig:
            print("[*] restoring original APK Signing Block (%d bytes)" % len(sig))
            splice_sigblock(a.out, sig)
        else:
            print("[*] source APK had no signing block - nothing to restore")

        with zipfile.ZipFile(a.out) as z:
            bad = z.testzip()
            if bad:
                sys.exit("output zip is corrupt at %s" % bad)
            assert a.path.encode() in z.read(target)
        print("\n[OK] wrote %s" % a.out)
        print("     Do NOT sign it. Now delete the app's oat/ directory and")
        print("     ship %s - see README steps 3-5." % a.path)
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
