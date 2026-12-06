#!/system/bin/sh
# OP13 port: make the STOCK vivo-services.jar report an under-display ultrasonic
# fingerprint sensor, with no .jar patch.
#
# PropertiesCreator.parseConfig() reads /sys/fp_id/fp_id, which cannot exist here
# (sysfs is kernfs). When that read fails it falls back to Settings.System:
#     cachedInfo = loadFpIdInfo(resolver)      // fp_type / fp_manufacturer / fp_module
#     if (TextUtils.isEmpty(fileValue))
#         return cachedInfo.isValid() ? cachedInfo : null
#
# *** WHY THE ORDER BELOW MATTERS - THIS BRICKED A BOOT ONCE ***
# Info.isValid() checks ONLY manufacturer and module. fp_type is read with a default
# of -1 and taken verbatim. So a PARTIAL state - manufacturer+module present, fp_type
# missing - passes isValid() and hands the framework sensor type -1. SystemUI then
# throws "IllegalArgumentException: Invalid SensorType value: -1" in
# FingerprintSensorTypeKt.toSensorType and crash-loops forever: black screen, no UI,
# device overheats, and with no UI you cannot grant root to recover.
#
# Therefore: write fp_type FIRST and fp_module LAST. fp_module is the key isValid()
# needs, so if this script is interrupted at any point the worst case is
# "isValid() == false" -> no sensor -> no FOD. Annoying, but it BOOTS.
# For the same reason the guard below re-checks all three, not just one: the old
# version tested fp_module alone, decided "already seeded" and skipped fp_type.
TAG=port_fod_type
i=0
while [ "$i" -lt 600 ]; do
    t=$(settings get system fp_type 2>/dev/null)
    m=$(settings get system fp_manufacturer 2>/dev/null)
    d=$(settings get system fp_module 2>/dev/null)
    if [ "$t" = "2" ] && [ "$m" = "goodix" ] && [ "$d" = "gum5328" ]; then
        log -t "$TAG" "fp id settings complete after $i tries"
        exit 0
    fi
    # order is deliberate: type first, module (the isValid key) last
    settings put system fp_type 2 2>/dev/null
    settings put system fp_manufacturer goodix 2>/dev/null
    settings put system fp_module gum5328 2>/dev/null
    i=$((i + 1))
    sleep 0.1
done
# Never leave a partial state behind: without fp_type, isValid() would still pass on
# manufacturer+module and hand SystemUI a -1 that crash-loops it.
if [ "$(settings get system fp_type 2>/dev/null)" != "2" ]; then
    settings delete system fp_module 2>/dev/null
    settings delete system fp_manufacturer 2>/dev/null
    log -t "$TAG" "could not seed fp_type; cleared the others to avoid sensor type -1"
fi
