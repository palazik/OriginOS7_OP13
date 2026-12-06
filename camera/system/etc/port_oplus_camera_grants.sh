#!/system/bin/sh
# OP13 port round 12: OnePlus Camera one-shot runtime grants (from oplus-camera-ota-helper
# grant-camera-permissions.sh, unchanged below this header). Started by op13_port_shims.rc.
# One-shot grants for module apps. No permanent polling and no global policy changes.
if [ "$1" != "--now" ]; then
  n=0
  while [ "$(getprop sys.boot_completed)" != "1" ] && [ "$n" -lt 90 ]; do
    sleep 2
    n=$((n + 1))
  done
fi
USER_ID=$(am get-current-user 2>/dev/null)
case "$USER_ID" in ''|*[!0-9]*) USER_ID=0;; esac
for PKG in com.oplus.camera com.oneplus.gallery com.oplus.aiunit com.oplus.stdid com.coloros.video com.oplus.appplatform; do
  pm path "$PKG" >/dev/null 2>&1 || continue
  for PERM in CAMERA RECORD_AUDIO READ_MEDIA_IMAGES READ_MEDIA_VIDEO READ_MEDIA_VISUAL_USER_SELECTED ACCESS_COARSE_LOCATION ACCESS_FINE_LOCATION BLUETOOTH_SCAN BLUETOOTH_CONNECT POST_NOTIFICATIONS ACCESS_LOCAL_NETWORK; do
    # PackageManager refuses permissions absent from the application's manifest.
    pm grant --user "$USER_ID" "$PKG" "android.permission.$PERM" >/dev/null 2>&1
  done
  for OP in MANAGE_EXTERNAL_STORAGE WRITE_SETTINGS; do
    cmd appops set --user "$USER_ID" "$PKG" "$OP" allow >/dev/null 2>&1
  done
done
cmd appops set --user "$USER_ID" com.oplus.camera SYSTEM_ALERT_WINDOW allow >/dev/null 2>&1
exit 0
