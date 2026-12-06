# camera

### cameraserver (needed for any camera and for face unlock)
- `tools/patch_camera_os7.py` (`TREE=<unpacked root>`, backups to `BACKUP_DIR`), on `cameraserver`,
  `libcameraservice.so` and `libvivocameraservice.so`:
  - vivo `getService` loops for its own camera providers (5 s × 100 retries) → `checkService`, counters → 0
  - `shouldSkipProvider` → false
  - UBSan traps → nop
  - Every site is checked against its original instruction.
- `debug.camera.vcf.provider=false` (in `init/`): OS7 inlines a filter that hides `vendor_qti/0` (our only
  provider) when this is unset. **Without it you get 0 cameras.**
- `patches/libvivo.pap.vivocameraprovider.client.so.patch`: no `waitForService` stall for the vivo provider.
- `tools/patch_vivo3rdalgo_wait.py` + `tools/patch_vivo3rdalgo_noexit.py`: Vivo3rdAlgoService waits 3×10 s and then
  `System.exit`s, blocking any camera app. Now no wait, no exit, empty algo list.

### OnePlus Camera instead of vivo Camera
vivo Camera needs ≥134 vivo CamX vendor tags, and the OP13 HAL has none, so it can't work.
OnePlus Camera is baked in with
[Maga-King/originos-oplus-camera-ota-helper](https://github.com/Maga-King/originos-oplus-camera-ota-helper):
- Run the helper against your tree.
- `tools/integrate_oplus_camera.py <helper module dir>` (`TREE=`) bakes its module into system/system_ext/vendor/odm
  plus canned configs, sepolicy and props.
- `system/etc/port_oplus_camera_grants.sh` grants its permissions at boot.

### Dock camera
`tools/patch_launcher_dock.py`: the BBKLauncher2 default hotseat camera → `com.oplus.camera/.Camera`.

Images: **system**, **system_ext**, **vendor**, **odm**.
