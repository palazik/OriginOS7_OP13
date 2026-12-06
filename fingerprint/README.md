# fingerprint: under-display fingerprint

This is our OriginOS 6 OnePlus FOD fix, unchanged for OS7 (same offsets in this HAL build):
- `tools/patch_fp_hal.py`: patches the OnePlus fingerprint HAL so finger down/up reaches vivo FingerprintUI as
  acquired-vendor 1/2. `patches/fingerprint_hal_uff.patch` is the resulting table for the OP13 HAL this port uses.
- `system/etc/port_fod_type.sh` + `snippets/`: seeds the vivo FOD type/fp_id props at boot (rc lines + canned
  config lines).
- `tools/patch_enroll_total.py`: FingerprintSettings enroll sample count. `tools/find_fod_anim_site.py`:
  FingerprintUI animation site. `tools/repack_dex_into_apk.py`: put a patched dex back.
- `vendor/etc/permissions/android.hardware.fingerprint.xml`.

Images: **odm**, **system**, **vendor**.
