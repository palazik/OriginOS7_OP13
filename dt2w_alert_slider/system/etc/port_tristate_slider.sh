#!/system/bin/sh
#
# OriginOS 7 port - OnePlus 13 alert slider -> Android ringer mode (OS6 fix, credit palaziks).
#
# vivo has no alert slider, so nothing in the ROM reads it. The hardware works:
# "oplus,hall_tri_state_key" emits KEY_F3 on every move (one key only - no position), and the
# position is in /proc/tristatekey/tri_state:
#
#   3 bottom -> NORMAL    2 middle -> VIBRATE    1 top -> SILENT
#
# getevent blocks, so this costs nothing while the slider is still. Every transition is logged
# (logcat -s port_slider); if a position is mapped wrong, swap it in the case below.
# OS7 change vs OS6: the event node is looked up by name instead of hardcoding event7.

TAG=port_slider
NAME='oplus,hall_tri_state_key'

apply() {
    v=$(cat /proc/tristatekey/tri_state 2>/dev/null)
    case "$v" in
        1) m=SILENT  ;;
        2) m=VIBRATE ;;
        3) m=NORMAL  ;;
        *) log -t "$TAG" "tri_state='$v' unrecognised, leaving ringer alone"; return ;;
    esac
    [ "$v" = "$last" ] && return
    last=$v
    log -t "$TAG" "tri_state=$v -> $m"
    cmd audio set-ringer-mode "$m" >/dev/null 2>&1 \
        || log -t "$TAG" "set-ringer-mode $m FAILED"
}

find_dev() {
    for d in /sys/class/input/event*; do
        [ "$(cat "$d/device/name" 2>/dev/null)" = "$NAME" ] && { echo "/dev/input/${d##*/}"; return; }
    done
    # fallback if sysfs names are not readable: ask getevent (uses /dev/input ioctls)
    getevent -pl 2>/dev/null | awk -v n="\"$NAME\"" '/^add device/{d=$4} $1=="name:" && $2==n {print d; exit}'
}

last=
apply

# ---- Double tap to wake (round 11b) --------------------------------------------------------
# vivo's toggle writes Settings.Secure double_tap_to_wake; PowerManagerService only passes it to
# the power HAL, which on the OnePlus vendor does not reach the touch IC. Apply it ourselves via
# the OPlus touch HAL (IOplusTouch txn 4 = touchWriteNodeFile):
#   node 1  DOUBLE_TAP_ENABLE_NODE   1/0
#   node 21 DOUBLE_TAP_INDEP_NODE    gesture bitmask, written decimal. Bit 1 = double tap ->
#           kernel "HBP set gesture_type(0x0001)". (Bit 16 = SINGLE tap, Gesture ID 16 - do not use.)
# Re-applied at every screen off (screen_toggled 0), so the toggle takes effect on the next lock.
TOUCH=vendor.oplus.hardware.touch.IOplusTouch/default
dt2w_apply() {
    want=$(settings get secure double_tap_to_wake 2>/dev/null)
    case "$want" in 1) en=1; mask=2 ;; *) en=0; mask=0 ;; esac
    [ "$en" = "$dt2w_last" ] && return
    service call $TOUCH 4 i32 0 i32 21 s16 $mask >/dev/null 2>&1 &&
    service call $TOUCH 4 i32 0 i32 1 s16 $en >/dev/null 2>&1 && dt2w_last=$en
    log -t "$TAG" "dt2w=$en (mask $mask)"
}
(
    dt2w_last=
    for i in 1 2 3 4 5 6 7 8 9 10; do
        service check $TOUCH 2>/dev/null | grep -q ': found' && break
        sleep 3
    done
    dt2w_apply
    while true; do
        logcat -b events -T 1 -s screen_toggled 2>/dev/null | while read -r line; do
            case "$line" in *"screen_toggled: 0"*) dt2w_apply ;; esac
        done
        sleep 5
    done
) &

while true; do
    dev=$(find_dev)
    if [ -z "$dev" ]; then
        log -t "$TAG" "input device '$NAME' not found, retrying in 30s"
        sleep 30
        continue
    fi
    log -t "$TAG" "following $dev"
    # one SYN per move; apply() ignores repeats of the same position
    getevent "$dev" 2>/dev/null | while read -r _ev; do
        apply
    done
    sleep 2
done
