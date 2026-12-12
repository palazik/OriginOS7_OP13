# init: port rc, defaults, props

- `system/etc/init/op13_port_shims.rc`: the port's own init file:
  - powercap shim
  - OnePlus camera permission grants
  - FOD type, alert slider + DT2W service
  - AOD low light mode (`aod_light_mode_set` = 1 at boot: no brightness jump going into full-screen AOD)
  - first-boot defaults
  - `port_ltpo` service: LTPO min fps, see [`ltpo/`](../ltpo)
- `system/etc/op13_port_defaults.sh`: one-shot settings at boot_completed (e.g. `realtime_blur_state 1`).
- `diffs/system_build.prop.diff`: every prop the port adds. Highlights:
  - `ro.port.cpu_display_name`: Settings CPU name.
  - `persist.sys.vivo.face.securecamera=1`: face unlock.
  - `debug.camera.vcf.provider=false`: **required**, otherwise cameraserver hides the Qualcomm provider and reports
    0 cameras (camera and face unlock die).
  - OnePlus camera privapp/aux lists.
  - vivo default sounds, `ro.vendor.vivo.product.*`.
  - `persist.oplus.display.vrr*` + `display_update_imminent_timeout_ms`: OnePlus LTPO/ADFR. ColorOS sets them
    in `my_product`, which a DSU doesn't have. *(not live-tested yet)*
  - `ro.launcher.blur.appLaunch=1`.
- `diffs/vivo_config.ini.diff`: vivo_config.ini changes (the final file is also in `hals/vendor/etc/`).

Images: **system**, **vendor**.
