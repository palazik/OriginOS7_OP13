# double tap to wake + alert slider

- `system/etc/port_tristate_slider.sh` (service in `init/op13_port_shims.rc`, needs the `proc_tristatekey` rule in
  `selinux/`):
  - **Alert slider:** waits on the `oplus,hall_tri_state_key` input node, looked up by name. Reads
    `/proc/tristatekey/tri_state` and sets the ringer mode (normal/vibrate/silent). Based on our OS6 slider fix.
  - **DT2W:** writes the OnePlus touch gesture nodes through the IOplusTouch HAL (node 1 = 1, node 21 mask 2 =
    double tap). Follows `secure double_tap_to_wake` and is re-applied on every screen-off.
- `system/usr/keylayout/touchpanel.kl`: double tap is `KEY_F4` (62) → `POWER`, so vivo's normal screen-on
  animation plays.

Images: **system**, **vendor**.
