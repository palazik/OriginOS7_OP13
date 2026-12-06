# stability: crashes and loops

| fix | where |
|---|---|
| **RescueParty reboot to recovery.** system_server's SensorService aborts on screen-on (`"bad access: a wrong tag"`: OP13 sensor HAL v2 vs a vivo framework built for v3). Assert tail returns (0x44dcc), vendor types copy `data[0]` (0x45354). | `patches/libsensorservice.so.patch` |
| **com.vivo.aiengine:persona FATAL.** Asset decryption returns null, causing an NPE in static init. Null now takes the handled IOException path. | `tools/patch_aiengine_asset.py` (AiEngine apk) |
| **.qtidataservices FATAL.** CneApp unregisters a never-registered callback, which Android 17 throws on. Now caught. | `tools/patch_cneapp_unregister.py` |
| **qesdk-secmanager loops** on `IQesdSys` lookups once a second, forever. `waitForService` → null (handled). | `patches/qesdk-secmanager.patch` |
| **syshealthmon / qsap_qapeservice / qesdk-secmanager SIGSYS loops.** Old minijail lists vs Android 17 bionic. Benign syscalls added. | `diffs/*.policy.diff` |
| **vperf / vivoem / netboosterd:** can't work on OP13 (closed lib, passthrough, vivo kernel driver). Set to `disabled`. | `diffs/*.rc.diff` |
| **frameworks-utils-service:** lazy-started for an app that isn't in the ROM. AIDL line commented out. qesdsys fragment emptied. | `diffs/` |

Done in the tree, nothing to ship:
- **com.vivo.pie** crash loop: delete `system/app/Libra/`.
- **com.vivo.vtouch** IllegalAccessError: delete `odm/etc/permissions/fake_camera_extensions.xml`.

Images: **system**, **system_ext**, **vendor**, **odm**.
