# vibration (OnePlus vibrator HAL + vivo effects)

vivo sends its own effect ids and "stepless" strengths. The OnePlus HAL returned -7/-8 for most of them, so most
haptics were silent.

- `tools/patch_oplus_vibrator_hal.py <odm vendor.oplus.hardware.vibrator-service> <out>` adds a code cave:
  - vivo strengths are accepted.
  - Effect ids are mapped the way ColorOS maps them: CLICK → wf1; on(ms) → wf7/2/6; unknown and vivo ids ≥21 → wf2.
  - vivo `+10000` ids (soft style) → OnePlus soft waveform set; follows vivo `touch_vibration_style`.
  - Magnitude is capped at 0x2906 (2400 mV, the ColorOS value).
  - **Ringtones** (vivo ids 301..521) → effect 2000+id with no repeat. That way the HAL plays the generated
    per-ringtone waveform.
- `tools/gen_ring_haptics.py <tree> [rate]` (needs ffmpeg + numpy) builds a haptic track from every ringtone,
  notification and alarm in `system/media/audio`:
  - onset detection on three bands
  - short pulses on the LRA resonance (~130 Hz), plus a light sustain layer
  - writes `odm/etc/vibrator/9999/def/effect_<2000+id>.bin`
  - adds `def_style` entries (8000 Hz play rate) to `odm/etc/vibrator/vibrator_effect.json`
  - The vibration follows the ringtone instead of buzzing once.

Images: **odm**.
