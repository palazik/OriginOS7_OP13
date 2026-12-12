# settings

| fix | how |
|---|---|
| **CPU name** in About phone. vivo reads it from its own HW tables, so it's blank on OP13. Now read from `ro.port.cpu_display_name`. | `tools/patch_settings_cpuname.py --apk Settings.apk --out ... --tools <jars>` |
| **Ported by** row in About phone, under Processor. | `smali/op13/PortedBy.smali`: add the class to Settings `classes3.dex` and call `Lop13/PortedBy;` once at the end of the Processor row's bind method (`eg.r.e(View)` in this build). A fixed view id stops it being added twice. |
| **Settings crash** on configuration change: `Material.w` NPE because `Material.a` (Scene) is null when AIOS init didn't run. Now `if (a == null) return;`. | `tools/patch_settings_material_npe.py` |
| **Battery shows 5000 mAh** (vivo X300 value). `vendor/overlay/VivoFrameworksResRRO.apk` overlays `power_profile`. Its `power_profile.xml` is replaced by OnePlus 13's (6000 mAh), keeping everything else and the signing block. *(not live-tested yet)* | `tools/patch_vrro_powerprofile.py VivoFrameworksResRRO.apk op13_power_profile.xml out.apk` (needs apktool, `APKTOOL=`) |
| **Show refresh rate** (developer options) shows the real panel rate. The toggle now writes `Settings.Global port_refresh_overlay` instead of enabling SurfaceFlinger's overlay; `port_ltpo.sh` runs the indicator. See [`ltpo/`](../ltpo). | `tools/patch_settings_refreshrate.py --apk Settings.apk --out ... --tools <jars>` |

Images: **system** (Settings), **vendor** (RRO).
