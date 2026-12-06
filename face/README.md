# face unlock

1. **Face HAL** (`patches/face_hal_uff.patch`, odm `vendor.oplus.hardware.biometrics.face@1.0-service_uff`):
   - 0x2b928 `strb wzr,[x0,#1]` → nop
   - 0x32374 `cbz w8` → `b` (checkToken keeps the full TEE path)
2. `persist.sys.vivo.face.securecamera=1` and the permission xmls in `vendor/etc/permissions/`.
3. The camera must work first: the face HAL opens the camera through cameraserver. Without the `camera/` fixes and
   `debug.camera.vcf.provider=false`, the face HAL waits for ICameraService, gets killed and loops.

Images: **odm**, **vendor**, **system**.
