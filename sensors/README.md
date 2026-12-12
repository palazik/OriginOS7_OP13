# sensors (OnePlus `vendor/lib64/sensors.qsh.so`)

| fix | how |
|---|---|
| **Raise to wake.** OnePlus pick_up_motion is reported as type 22; vivo's FaceUI/SystemUI/NightPearl listen for vivo's wake-up pick-up type 66538. Retyped. (Same as our OS6 fix; the file is identical.) | `patches/sensors.qsh.so.raise_to_wake.patch` |
| **Smart AOD (show on movement, hide when still).** Qualcomm `oplus_amd` (absolute motion detector) is reported as vivo `TYPE_VIVOMOTION_DETECT` 66540, which VivoDaemonService and NightPearl use. Same idea as jkoo's wake HAL, but OP13 already has the right sensor, so it's a retype instead of a new HAL. | `tools/patch_qsh_vivomotion.py in out` |
| **Auto brightness.** OP13 sets `ro.vendor.oplus.sensor.high_pwm_rgb=true`, so `oplus_ambient_light_module_init` never registers a type-5 light sensor, and vivo's brightness has no lux. 0x40450 `cbz` → `b` registers it anyway. jkoo's light_hal showed what vivo needs from the light sensor. | `tools/patch_qsh_light.py in out` |
| **Composer crash loop once the light sensor exists** (screen off/on at boot animation). vivo's system side sends light events as the 16-float `data` payload; OnePlus's `libsensorndkbridge.so` expects `scalar` and asserts "bad access: a wrong tag" in the display composer. The bridge now reads the first float (= lux), and any other mismatch returns instead of aborting. **Required together with the auto brightness patch.** | `tools/patch_sensorndkbridge.py vendor/lib64/libsensorndkbridge.so out` |
| **Auto brightness stuck at one level.** vivo's `libsensorservice_ex.so` has the X300 under-display light algorithm hard-coded on (`RootFusion::isUnderLight()` = 1) and rewrites every light reading, which gives lux 0 on OP13 data. Light readings now skip it and keep the OnePlus HAL lux; vivo's Light Policy brightness logic still runs. | `tools/patch_sensorservice_ex_light.py system/lib64/libsensorservice_ex.so out` |
| **Auto brightness only goes up, works once until toggled.** vivo's `PolicyManager.needChangeBrightness` blocks changes while `LightCoverManager` thinks the sensor is covered. The default cover check is the proximity sensor (covered below 5.0), and it keeps the last proximity value after the listener stops, so a stale "near" (OnePlus reports 0.0) leaves brightness stuck. `mUseLightCoverSensor` switches vivo to its light-cover sensor type, which doesn't exist on OP13 and so never reports covered. | `diffs/SensorFrameworkConfig.json.diff` (system) |

Apply in that order, on the stock file. The four auto-brightness rows together are live-tested: brightness follows
the room up and down without toggling.
Images: **vendor**, **system**.
