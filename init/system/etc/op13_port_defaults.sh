#!/system/bin/sh
# OP13 port: first-boot setting defaults that vivo normally writes elsewhere.
# (Round 9's navigation_gesture_on seeding was reverted in round 10: the missing bottom space
#  came from the OS6 vivo_config.ini lacking the OS7 glass/AIOS sections, not from this key.)

# realtime_blur_state (OS6 blur fix, step 6): vivo-services AppBoostPolicy.isRealTimeBlurEnabled()
# = isSM8850 && Settings.System realtime_blur_state == 1. No property backs it (default -1).
# Only seed it when unset, so a user/vivo-written value is kept.
v=$(/system/bin/settings get system realtime_blur_state 2>/dev/null)
case "$v" in
    ""|null) /system/bin/settings put system realtime_blur_state 1 ;;
esac

