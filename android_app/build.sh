#!/usr/bin/env bash
# Builds build/HoopsControl.apk without Gradle. Needs: Android build-tools 34, platform 34 android.jar, r8.jar (8.13+), JDK.
# Set SDK to a folder holding android-14/ (build-tools), android-34-ext12/ (platform) and r8.jar.
set -euo pipefail
cd "$(dirname "$0")"
SDK=${SDK:-/home/user/androidsdk}
BT=$SDK/android-14
AJ=$SDK/android-34-ext12/android.jar
R8=$SDK/r8.jar
rm -rf build && mkdir -p build/classes build/dex
"$BT/aapt2" compile --dir res -o build/res.zip
"$BT/aapt2" link -o build/base.apk -I "$AJ" --manifest AndroidManifest.xml build/res.zip \
  --min-sdk-version 21 --target-sdk-version 34 --version-code 3 --version-name 3.0
javac -Xlint:-options -source 8 -target 8 -encoding UTF-8 \
  -bootclasspath "$AJ:$BT/core-lambda-stubs.jar" -d build/classes $(find src -name '*.java')
java -cp "$R8" com.android.tools.r8.D8 --release --min-api 21 --lib "$AJ" \
  --output build/dex $(find build/classes -name '*.class')
cp build/base.apk build/unsigned.apk
(cd build/dex && zip -q ../unsigned.apk classes.dex)
"$BT/zipalign" -f -p 4 build/unsigned.apk build/aligned.apk
[ -f debug.keystore ] || keytool -genkeypair -keystore debug.keystore -storepass android -keypass android \
  -alias hoops -keyalg RSA -keysize 2048 -validity 10000 -dname "CN=Hoops"
"$BT/apksigner" sign --ks debug.keystore --ks-pass pass:android --key-pass pass:android \
  --out build/HoopsControl.apk build/aligned.apk
"$BT/apksigner" verify build/HoopsControl.apk
echo "OK: build/HoopsControl.apk"
