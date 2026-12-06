# boot: getting OriginOS 7 to boot on OnePlus 13

| file | fix |
|---|---|
| `patches/init.real.patch` | vivo `init` (renamed `init.real`): **0x1f413c**, a bt_log/bootloader-identity gate that rebooted a non-vivo device, is forced to continue. **0x1f5838**: SELinux enforcement goes down the permissive branch (DSU bring-up). |
| `patches/bspconfig_tool.patch` | `/system/bin/bspconfig_tool` **0x81178**: the same gate, which rebooted as "vinit" after a random delay, now exits PASS. |
| `diffs/vendor_manifest_sun.xml.diff` | Dropped the duplicate fqnames and the `max-level="8"` entries that made hwservicemanager reject the manifests. Later removed the HIDL configstore and vperf (see hals/stability). |
| `diffs/system_manifest.xml.diff`, `diffs/system_ext_manifest.xml.diff`, `diffs/hidl_allocator.xml.diff` | Same VINTF cleanup for system/system_ext. |

```
python3 common/binpatch.py boot/patches/init.real.patch system/bin/init.real init.real.new && mv init.real.new system/bin/init.real
```
Images: **system**, **system_ext**, **vendor**.
