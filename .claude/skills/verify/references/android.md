# Android (emulator)

The repo's Android CLAUDE.md names the JDK, build variant and Gradle tasks. Use those. The values below are placeholders.

## Setup

```bash
OUT=${TMPDIR:-/tmp}/verify/<run-id>; mkdir -p "$OUT"
export ANDROID_HOME=${ANDROID_HOME:-$HOME/Library/Android/sdk}
export PATH="$ANDROID_HOME/platform-tools:$ANDROID_HOME/emulator:$PATH"
emulator -list-avds
adb devices | grep -q emulator || { emulator -avd <avd> -no-window -no-audio -no-boot-anim -no-snapshot-save >"$OUT/emulator.log" 2>&1 & STARTED_EMU=1; }
adb wait-for-device
until [ "$(adb shell getprop sys.boot_completed | tr -d '\r')" = 1 ]; do sleep 2; done
adb shell input keyevent KEYCODE_WAKEUP && adb shell wm dismiss-keyguard   # boot_completed fires while the lock screen is still up
adb shell settings put global animator_duration_scale 0
adb shell settings put global transition_animation_scale 0
adb shell settings put global window_animation_scale 0
```

No AVD: report UNVERIFIED with the `sdkmanager` / `avdmanager create avd` commands for the repo's compileSdk.

## Build, install, launch

```bash
JAVA_HOME=$(/usr/libexec/java_home -v <jdk>) ./gradlew :app:assemble<Variant>Debug
APK=$(ls app/build/outputs/apk/<variant>/debug/*.apk | head -1)
adb install -r "$APK"
PKG=<applicationId + suffix for the variant>        # from app/build.gradle*, or: adb shell pm list packages | grep <name>
adb shell monkey -p "$PKG" -c android.intent.category.LAUNCHER 1
adb exec-out screencap -p > "$OUT/android-<feature>.png"
```

## Record
`screenrecord` stops after 180 s. For a longer flow, record in parts (`android-after-1.mp4`, `-2`, ...).
```bash
adb shell screenrecord --time-limit 180 /sdcard/verify.mp4 & REC=$!
# ... launch and drive the flow ...
adb shell pkill -INT screenrecord; wait $REC; sleep 1
adb pull /sdcard/verify.mp4 "$OUT/android-after.mp4" && adb shell rm /sdcard/verify.mp4
```

## Driving and asserting

Prefer instrumented tests when one covers the feature (feature map `android:` line, or `app/src/androidTest`):

```bash
JAVA_HOME=$(/usr/libexec/java_home -v <jdk>) ./gradlew :app:connected<Variant>DebugAndroidTest \
  -Pandroid.testInstrumentationRunnerArguments.class=<fully.qualified.TestClass>
```

For flows no test covers, drive the device directly and assert on the UI tree:

```bash
adb shell uiautomator dump /sdcard/ui.xml >/dev/null && adb pull /sdcard/ui.xml "$OUT/ui.xml" >/dev/null
grep -o 'text="[^"]*"\|content-desc="[^"]*"\|resource-id="[^"]*"' "$OUT/ui.xml" | head -50
# find the node's bounds="[x1,y1][x2,y2]", tap its centre
adb shell input tap <x> <y>
adb shell input text "hello%sworld"       # %s = space
adb shell input keyevent KEYCODE_ENTER    # or KEYCODE_BACK
```

Re-dump after each action and assert that the expected text or node is present. Compose `testTag`s show up as `resource-id` only if the app sets `testTagsAsResourceId`. Otherwise match on text or content-desc.

## Other states and failure checks

- Crash check (always): `adb logcat -b crash -d` must be empty for the run; `adb logcat -d --pid=$(adb shell pidof -s "$PKG") | tail -80`
- Dark mode: `adb shell cmd uimode night yes`
- Offline: `adb shell svc wifi disable && adb shell svc data disable` (re-enable after)
- Rotation: `adb shell settings put system accelerometer_rotation 0 && adb shell settings put system user_rotation 1`
- Reset state: `adb shell pm clear "$PKG"`

## Clean up

Only if `STARTED_EMU=1`: `adb emu kill`. Restore any settings you changed.
