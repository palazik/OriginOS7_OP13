#!/usr/bin/env python3
"""CneApp (.qtidataservices): DataCallAgent$Tracker.destroyNetworkRequest() unregisters a
NetworkCallback that may never have been registered; Android 17 throws IllegalArgumentException
("NetworkCallback was not registered") and the process dies. Catch and ignore it."""
import argparse, os, re, shutil, sys, tempfile, zipfile
sys.path.insert(0, str(__import__('pathlib').Path(__file__).resolve().parents[2] / 'common'))
import patch_nightpearl_aod as np  # noqa
ap = argparse.ArgumentParser(); ap.add_argument("--apk"); ap.add_argument("--out"); ap.add_argument("--tools"); a = ap.parse_args()
bak, sma = np._jars(a.tools); work = tempfile.mkdtemp(prefix="cne-")
NEW = """.method public destroyNetworkRequest()V
    .registers 3
    iget-object v0, p0, Lcom/qualcomm/qti/cne/datacall/DataCallAgent$Tracker;->mConnectivityManager:Landroid/net/ConnectivityManager;
    iget-object v1, p0, Lcom/qualcomm/qti/cne/datacall/DataCallAgent$Tracker;->mNetworkCallback:Landroid/net/ConnectivityManager$NetworkCallback;
    # OP13 port: callback may never have been registered (Android 17 throws) - ignore
    :try_start_op13
    invoke-virtual {v0, v1}, Landroid/net/ConnectivityManager;->unregisterNetworkCallback(Landroid/net/ConnectivityManager$NetworkCallback;)V
    :try_end_op13
    .catch Ljava/lang/IllegalArgumentException; {:try_start_op13 .. :try_end_op13} :catch_op13
    return-void
    :catch_op13
    move-exception v0
    return-void
.end method"""
try:
    z = zipfile.ZipFile(a.apk); tg = "classes.dex"
    dp = os.path.join(work, tg); open(dp, "wb").write(z.read(tg)); z.close()
    src = os.path.join(work, "s"); np.baksmali(bak, dp, src)
    p = os.path.join(src, "com/qualcomm/qti/cne/datacall/DataCallAgent$Tracker.smali"); t = open(p, encoding="utf-8").read()
    m = re.search(r"^\.method public destroyNetworkRequest\(\)V\n.*?^\.end method", t, re.S | re.M)
    body = re.sub(r"^\s*(\.line \d+)?\n", "", m.group(0), flags=re.M)
    if "op13" in body: sys.exit("already patched")
    calls = re.findall(r"invoke-\S+ [^\n]+", body)
    if calls != ["invoke-virtual {v0, v1}, Landroid/net/ConnectivityManager;->unregisterNetworkCallback(Landroid/net/ConnectivityManager$NetworkCallback;)V"]:
        sys.exit("unexpected body: %r" % calls)
    open(p, "w", encoding="utf-8").write(t[:m.start()] + NEW + t[m.end():])
    nd = os.path.join(work, "p.dex"); np.smali(sma, src, nd)
    np.repack(a.apk, tg, open(nd, "rb").read(), a.out)
    sig = np.extract_sigblock(a.apk)
    if sig: np.splice_sigblock(a.out, sig)
    with zipfile.ZipFile(a.out) as z: assert z.testzip() is None
    print("[OK]", a.out)
finally:
    shutil.rmtree(work, ignore_errors=True)
