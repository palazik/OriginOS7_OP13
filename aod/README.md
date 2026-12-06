# AOD

- **Normal AOD** works out of the box (NightPearl via VivoDisplayStateService).
- **Full-screen AOD**: vivo enables it only if `/sys/lcm/aod_disp_info` reports `support_full_screen`. That node
  doesn't exist on OnePlus.
  - `system/etc/aod_disp_info` provides the values.
  - Repoint the read in **VivoDaemonService.apk** (`h5/d <init>`) and NightPearl to `/system/etc/aod_disp_info`
    with `common/patch_nightpearl_aod.py` (our OS6 full-screen AOD fix).
  - Keep `ro.vivo.keyguard_full_aod.enable=1`. Delete the app's oat.
  - **Do not** set `doze_always_on=1`: the AOSP doze dream then hides the clock and notifications.
- **AOD brightness**:
  - `op13_port_shims.rc` writes `aod_light_mode_set` = 1 at boot (no jump when the panel enters LP2).
  - `tools/patch_plugin_aodnit.py` + `smali/com/vivo/port/AodNit.smali` (SystemUIPlugin) map vivo AOD levels to
    the OnePlus panel's two levels and aim the fade at them.
- **Still open:** with LTPO the AOD may still run at 120 Hz (see `init/` VRR props, not yet tested).

Images: **system**, **system_ext** (where your NightPearl/VivoDaemonService/SystemUIPlugin live).
