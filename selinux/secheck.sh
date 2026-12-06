#!/bin/bash
# Full split-policy compile with init's secilc flags (vendor 202404). Prints COMPILE_OK on success.
R=${TREE:-.}; SE=${SECILC:-secilc}
P=$R/system/system/etc/selinux; F=("$P/plat_sepolicy.cil" "$P/mapping/202404.cil")
[ -f $P/mapping/202404.compat.cil ] && F+=("$P/mapping/202404.compat.cil")
F+=("$R/system_ext/etc/selinux/system_ext_sepolicy.cil" "$R/system_ext/etc/selinux/mapping/202404.cil")
F+=("$R/product/etc/selinux/product_sepolicy.cil" "$R/product/etc/selinux/mapping/202404.cil")
F+=("$R/vendor/etc/selinux/plat_pub_versioned.cil" "$R/vendor/etc/selinux/vendor_sepolicy.cil")
[ -f $P/plat_sepolicy_genfs_202404.cil ] && F+=("$P/plat_sepolicy_genfs_202404.cil")
$SE -m -M true -G -N -c 30 -o /tmp/sepolicy.out -f /dev/null "${F[@]}" && echo COMPILE_OK
