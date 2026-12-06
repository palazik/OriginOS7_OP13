# common

- `binpatch.py table.patch in out`: applies a `*.patch` table and checks the original bytes first.
- `patch_nightpearl_aod.py`: APK dex patch helper (baksmali/smali or APKEditor, keeps the APK signing block,
  zip alignment). Most `tools/*.py` import it from here.
