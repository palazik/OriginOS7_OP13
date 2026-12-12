# ltpo: OnePlus ADFR "SA min fps" (LTPO idle refresh)

**Live-tested:** with the panel's TE counter on, the panel runs at 120 Hz while scrolling and drops to 1 Hz within
~0.3 s of stopping, same as ColorOS (tested at normal brightness, 1080p).

## Why LTPO is off on a stock port
On ColorOS the panel only drops below the mode rate (120/90/60) when it's told a **min fps**:

1. system_server `OPlusSAManager` picks a min fps from the panel brightness
   (`my_product/etc/oplus_vrr_config.json`, `sa_backlight_strategy`: <=20 nit keep the mode rate, <=50 nit 30 Hz,
   <=70 nit 10 Hz, brighter 1 Hz).
2. SurfaceFlinger packs it as `0x5c000000 | 0x00c00000 | 0x8100 (fake frame) | 0x80 | fps` and sends it with
   `vendor.qti.hardware.display.config.IDisplayConfig` `setQsyncMode(0, value)` (binder code 39).
3. The OnePlus composer (`libsdmcore` `DisplayBuiltIn::SetQSyncMode`) sees top byte `0x5c`, writes the DRM
   "Qsync min fps" property, and the kernel ADFR sends `qcom,mdss-dsi-(hpwm-)adfr-min-fps-N-command` to the panel.

vivo's SurfaceFlinger drives LTPO through `/sys/lcm/ltpo_mode`, which the OnePlus kernel doesn't have, so step 1-2
never happen and the panel self-refreshes at the mode rate.

## The fix
`system/etc/port_ltpo.sh`, started at `sys.boot_completed` by `init/system/etc/init/op13_port_shims.rc`
(`service port_ltpo`, root, `seclabel u:r:shell:s0`). Every second it:
- maps `/sys/class/backlight/panel0-backlight/brightness` to the ColorOS thresholds
  (DBV <=300 / <=700 / <=950 / above, from `odm/etc/p_3_a0019_backlight_data.xml`: 2 nit = 40, 100 nit = 1314);
- sends the ColorOS value with `service call ... IDisplayConfig/default 39 i32 0 i32 <0x5cc08180 + fps>`;
- re-sends after every refresh-mode switch, because the kernel resets the min fps to the mode rate
  (`oplus_adfr_status_reset`) each time. ColorOS's SurfaceFlinger does the same.

Needs the `shell` rules at the end of [`selinux/diffs/vendor_sepolicy.cil.diff`](../selinux/diffs/vendor_sepolicy.cil.diff)
(IDisplayConfig find + composer binder, read the display sysfs nodes, write `test_te`), plus:
- `config/system_fs_config`: `system/system/etc/port_ltpo.sh 0 0 0644`
- `config/system_file_contexts`: `/system/system/etc/port_ltpo\.sh u:object_r:system_file:s0`

## "Show refresh rate" with the real rate
Android's "Show refresh rate" overlay shows the **SurfaceFlinger mode** (120/90/60), so it reads 120 while the
panel idles at 1 Hz. ColorOS's indicator reads the panel's TE counter (`oplus_display/test_te`) instead.
vivo's SurfaceFlinger can't be fed the real rate (the OnePlus composer has no refresh-rate debug callback; vivo's
own "Promotion" path needs vivo's `/sys/lcm/ltpo_mode`), so:

- **Settings** ([`settings/tools/patch_settings_refreshrate.py`](../settings/tools/patch_settings_refreshrate.py)):
  the developer-options toggle writes `Settings.Global port_refresh_overlay` instead of SurfaceFlinger code 1034.
- **`port_ltpo.sh`** watches that setting, turns the TE counter on (writes `test_te` only on a change: writing
  1 twice gives a kernel "unbalanced irq enable" warning) and runs the indicator.
- **`system/etc/port_refreshrate.jar`** ([source](refreshrate_overlay), `build.sh` needs only javac + d8):
  `CLASSPATH=... app_process /system/bin com.port.refreshrate.Main` as root. It creates its own top-most
  SurfaceFlinger layer (like the stock overlay; Settings hides app overlays, and Android 16+ refuses window
  sessions to processes it didn't start) and draws the TE value the stock way: AOSP `SevenSegmentDrawer`
  digits, red (60 Hz and below) to green (120 Hz), 80% alpha, same place and size (pixel-compared with the
  stock overlay at 1080p; scales with the resolution setting). Reads `test_te` every 200 ms; a single redraw
  doesn't wake the panel, so it shows 1 Hz while idle.
- `config/system_fs_config`: `system/system/etc/port_refreshrate.jar 0 0 0644`,
  `config/system_file_contexts`: `/system/system/etc/port_refreshrate\.jar u:object_r:system_file:s0`

Live-tested (root, bind-mounted Settings): toggle on -> red "1" idle, green "120" scrolling, shown over
Settings too; toggle off -> gone. *(not flashed yet)*

Without the overlay: `adb shell setprop debug.port.ltpo_te 1` then `adb shell getprop debug.port.panel_hz`.
The kernel log shows the ADFR commands: `adb shell logcat -b kernel | grep ADFR`.

Images: **system**, **vendor**.
