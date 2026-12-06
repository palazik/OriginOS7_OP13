# selinux

- `diffs/vendor_sepolicy.cil.diff`: everything the port adds to `vendor/etc/selinux/vendor_sepolicy.cil`:
  - vivo configstore AIDL domain
  - alert slider `proc_tristatekey` read
  - allow rules generated from every real denial seen
  - OnePlus camera policy (from the camera helper's `sepolicy.rule`)
- `secheck.sh`: compiles the whole split policy offline, with init's own arguments, before you flash:
  `TREE=/path/to/unpacked SECILC=/path/to/secilc ./secheck.sh`. Build `secilc` from
  [SELinuxProject/selinux](https://github.com/SELinuxProject/selinux). If it prints `COMPILE_OK`, the device will
  compile it too.

The odm `precompiled_sepolicy` hashes don't match on a DSU, so the device always compiles from CIL. A broken CIL
means no boot.

Images: **vendor**.
