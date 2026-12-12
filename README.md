# OriginOS 7 for OnePlus 13 (DSU port)

All the fixes used to port **OriginOS 7** (vivo X300 Ultra, PD2547, Android 17) to the **OnePlus 13** as a DSU.
Each folder is one area of the port, with its own README, the tools that make the change and the
files/diffs it adds.

**This is not a ROM.** Nothing here builds images for you: you need your own OriginOS 7 dump and
OnePlus 13 stock vendor/odm. Then apply the folders you need to the unpacked partitions and repack.

## Credits
- **[@matejkoo217](https://github.com/matejkoo217) (jkoo)**: helped with a lot of the fixes in this port and in
  the OriginOS 6 port it grew out of. The vivo HAL set and its configs in [`hals/`](hals) are based on his
  [OriginOS6](https://github.com/matejkoo217/OriginOS6) repo. His work and advice (HALs, wake HAL, light HAL,
  NFC and more) showed the way for many of the fixes here. Huge thanks.
- [Maga-King/originos-oplus-camera-ota-helper](https://github.com/Maga-King/originos-oplus-camera-ota-helper): OnePlus camera on OriginOS ([`camera/`](camera)).
- [SELinuxProject/selinux](https://github.com/SELinuxProject/selinux): `secilc` for offline policy checks.
- **palazik**: the port and the fixes.

## Folders
| folder | what |
|---|---|
| [boot](boot) | vivo init / bspconfig_tool reboot gates, permissive, VINTF manifest fixes |
| [hals](hals) | vivo HALs + configs (jkoo's iQOO 11 set as we run it) |
| [init](init) | port init rc, boot-time defaults, build.prop + vivo_config.ini changes |
| [selinux](selinux) | vendor CIL additions + offline compile check |
| [stability](stability) | system_server SensorService abort, app crash loops, service loops |
| [settings](settings) | CPU name, "Ported by", Settings crash, 6000 mAh battery |
| [fingerprint](fingerprint) | under-display fingerprint (from the OS6 fix) |
| [face](face) | face unlock |
| [camera](camera) | cameraserver patches, OnePlus Camera, dock camera |
| [aod](aod) | normal + full-screen AOD, AOD brightness |
| [sensors](sensors) | raise to wake, vivo motion, auto brightness |
| [ltpo](ltpo) | LTPO idle refresh (ADFR min fps), work in progress |
| [vibration](vibration) | OnePlus vibrator HAL for vivo effects, ringtone haptics that follow the sound |
| [dt2w_alert_slider](dt2w_alert_slider) | double tap to wake, alert slider |
| [common](common) | shared helpers (`binpatch.py`, APK dex patch helper) |

## How the patches are shipped
- **`*.patch` tables** (`offset old new`, hex): apply with `common/binpatch.py table.patch in out`. It refuses
  to write if the original bytes differ, which means a different build.
- **`tools/*.py`**: smali/binary patchers. APK tools take `--apk in --out out --tools <dir with baksmali*.jar and
  smali*.jar>` (or APKEditor.jar). The APK signing block is kept; delete the app's `oat/` folder after patching.
- **`diffs/`**: unified diffs against the stock OriginOS 7 file.
- Writing to a hardlinked tree? Write a new file and `mv` it over the old one, never edit in place.

## Don't
- **Don't patch framework jars** (`services.jar`, `vivo-services.jar`, ...). vivo's ART rejects rebuilt framework
  dex ("openDexFile load detect error"), so system_server bootloops. Every fix here avoids them.
- No Magisk/KSU modules are needed. Everything is meant to be baked into the images.

## Disclaimer
Provided AS IS, without warranty. You flash it at your own risk. The binaries in `hals/` belong to vivo and are
shared only for porting/research, as in the original repo. The MIT license covers the scripts and docs only.
