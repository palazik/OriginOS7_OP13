#!/bin/sh
# Builds port_refreshrate.jar (dex only, run with app_process). Needs javac + d8.
# The stubs/ are compile-time signatures of the few framework classes used; they are not shipped.
set -e
cd "$(dirname "$0")"
rm -rf build; mkdir -p build/stubcls build/cls build/dex
javac -d build/stubcls $(find stubs -name '*.java')
javac --release 11 -cp build/stubcls -d build/cls src/com/port/refreshrate/Main.java
d8 --min-api 30 --output build/dex $(find build/cls -name '*.class')
(cd build/dex && zip -q ../port_refreshrate.jar classes.dex)
echo "[OK] build/port_refreshrate.jar"
