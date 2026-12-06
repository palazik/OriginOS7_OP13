# hals: vivo HALs + configs

Base: the iQOO 11 (VNDK 33) vivo HAL set from
[@matejkoo217's OriginOS6 `hals/`](https://github.com/matejkoo217/OriginOS6/tree/main/hals). Thanks jkoo!
The files here are **the versions this port runs**:

- 221 files are byte-identical to jkoo's set.
- 8 files are changed for this port (list in `.changed_vs_jkoo`):
  - `vendor.vivo.hardware.configstore@1.0-service` + rc, `libiniparser.so`: replaced by the **AIDL** configstore
    from our OS6 blur fix (SurfaceFlinger asks for `IVivoConfigStore/default`; without it blur/liquid glass is gone).
  - `vendor.vivo.hardware.vperf@1.0-service.rc`, `vendor.factory.hardware.vivoem@1.0-service.rc`: `disabled`
    (vperf needs vivo's closed `libperfgluelayer.so`; vivoem exits 1 forever).
  - `vendor.vivo.hardware.bspservice@1.0-service.rc`: not started and no longer `critical`. vivo's BSP security HAL
    needs vivo-only libs and /proc nodes, and as a critical service its crash loop rebooted the phone.
  - `vivo_config.ini`: OS6-proven base plus the OS7 software sections (originui feature 17.2, glass effect, liquid
    fusion, multitask, ...). Most `vivo.hardware.*`, brightness and curve sections stay out on purpose.
  - `VivoFrameworksResRRO.apk`: power profile replaced by OnePlus 13's, so About phone shows **6000 mAh**
    (see `settings/`).
- 6 extra files (not in jkoo's set):
  - AIDL configstore: `vendor.vivo.hardware.configstore-V1-ndk.so`, `libconfigstoreutils.so`, `...@1.0-impl.so`,
    `vivo.configstore.xml`.
  - `libsysutils.so` and `android.hardware.vibrator-V2-ndk.so`: missing dependencies of `vivoasem-hal`.

`config/vendor_file_contexts.add` and `config/vendor_fs_config.add` are the exact lines our `config/` uses for these
files. Append them to the canned configs. The SELinux types they need are in `selinux/`.

Images: **vendor**.
