#!/system/bin/sh
#
# OriginOS 7 port - OnePlus 13 LTPO (ADFR "SA min fps"), round 17 (+ round 18: re-send on every mode change, test_te readout, real refresh rate overlay).
#
# What ColorOS does (captured live on ColorOS 16, logs_cos_ltpo/):
#   system_server OPlusSAManager picks a min fps from the panel brightness
#   (my_product/etc/oplus_vrr_config.json sa_backlight_strategy:
#      <=20 nit -> current rate, <=50 -> 30, <=70 -> 10, above -> 1 Hz),
#   SurfaceFlinger packs it as 0x5c000000 | 0x00c00000 | fakeframe 0x8100 | 0x80 | fps and sends it with
#   vendor.qti.hardware.display.config.IDisplayConfig setQsyncMode(display 0, value) = binder code 39.
#   The OnePlus composer (libsdmcore DisplayBuiltIn::SetQSyncMode) treats top byte 0x5c as
#   OPlusSetQSyncMinFps and writes the DRM "Qsync min fps" property; the kernel ADFR then lets the
#   panel self-refresh down to that rate while idle (sysfs oplus_display/min_fps shows it).
# vivo's framework/SurfaceFlinger never sends it (vivo uses /sys/lcm/ltpo_mode, absent here), so the
# panel stayed at the mode rate. This loop sends the same value ColorOS sends.
#
# The kernel resets min fps to the mode rate on every refresh-rate switch, so the value is re-sent
# whenever oplus_display/min_fps differs from the target (only sysfs reads otherwise).
# Brightness -> nits: odm/etc/p_3_a0019_backlight_data.xml (2 nit = 40, 100 nit = 1314, ~linear;
# ColorOS logged 91 nit at DBV ~1241). Thresholds are rounded up so low brightness never drops early.

TAG=port_ltpo
SVC=vendor.qti.hardware.display.config.IDisplayConfig/default
NODE=/sys/kernel/oplus_display/min_fps
INFO=/sys/kernel/oplus_display/dump_info
BL=/sys/class/backlight/panel0-backlight/brightness
TE=/sys/kernel/oplus_display/test_te
BASE=1556119936   # 0x5cc08180

OVJAR=/system/etc/port_refreshrate.jar
OVCLS=com.port.refreshrate.Main

# Real panel refresh rate (what ColorOS's indicator shows; SurfaceFlinger's overlay only shows the
# mode 120/90/60). Developer options "Show refresh rate" (patched Settings) writes
# Settings.Global port_refresh_overlay; then the TE counter goes on and port_refreshrate.jar
# (root app_process, its own top SurfaceFlinger layer) draws it in the stock overlay style.
# Without the overlay: setprop debug.port.ltpo_te 1 and read getprop debug.port.panel_hz.
ovpid=""
ov_running() { [ -n "$ovpid" ] && kill -0 "$ovpid" 2>/dev/null; }

# wait for the composer's IDisplayConfig
n=0
until service check "$SVC" 2>/dev/null | grep -q ': found'; do
    n=$((n + 1)); [ $n -gt 60 ] && { log -t $TAG "IDisplayConfig not found, giving up"; exit 0; }
    sleep 2
done
log -t $TAG "started"

last=""; lastr=""; te=0; lasthz=""; ov=0; tick=0
while true; do
    # overlay toggle: checked every 2 s (one binder call), app restarted if it was killed
    if [ $((tick % 2)) = 0 ]; then
        o=$(settings get global port_refresh_overlay 2>/dev/null); [ "$o" = 1 ] || o=0
        if [ $o = 1 ]; then
            if ! ov_running; then
                CLASSPATH=$OVJAR app_process /system/bin $OVCLS </dev/null >/dev/null 2>&1 &
                ovpid=$!
                [ $ov = 0 ] && log -t $TAG "refresh rate overlay on"
            fi
        elif [ $ov = 1 ]; then
            ov_running && kill "$ovpid"
            ovpid=""
            log -t $TAG "refresh rate overlay off"
        fi
        ov=$o
    fi
    tick=$((tick + 1))
    want=$(getprop debug.port.ltpo_te); [ "$want" = 1 ] || want=$ov
    if [ "$want" != "$te" ]; then
        echo $want > $TE 2>/dev/null; te=$want
        [ $te = 0 ] && { setprop debug.port.panel_hz ""; lasthz=""; }
    fi
    if [ $te = 1 ] && [ "$(getprop debug.port.ltpo_te)" = 1 ]; then
        hz=$(cat $TE 2>/dev/null)
        if [ "$hz" != "$lasthz" ]; then
            setprop debug.port.panel_hz "$hz"; log -t $TAG "panel refresh ${hz} Hz"; lasthz=$hz
        fi
    fi
    b=$(cat $BL 2>/dev/null); b=${b:-0}
    if [ "$b" -gt 0 ]; then
        r=$(cat $INFO 2>/dev/null); r=${r##*frame_rate=}; r=${r%%,*}
        case "$r" in ''|*[!0-9]*) r=120 ;; esac
        if   [ "$b" -le 300 ]; then t=$r    # <= ~20 nit: no drop (flicker)
        elif [ "$b" -le 700 ]; then t=30    # <= ~50 nit
        elif [ "$b" -le 950 ]; then t=10    # <= ~70 nit
        else                        t=1
        fi
        [ "$t" -gt "$r" ] && t=$r
        cur=$(cat $NODE 2>/dev/null)
        if [ "$cur" != "$t" ] || [ "$t" != "$last" ] || [ "$r" != "$lastr" ]; then
            service call "$SVC" 39 i32 0 i32 $((BASE + t)) >/dev/null 2>&1
            [ "$t" != "$last" ] && log -t $TAG "bl=$b rate=$r min_fps $cur -> $t"
            last=$t; lastr=$r
        fi
    fi
    sleep 1
done
