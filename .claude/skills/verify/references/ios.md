# iOS (simulator)

The repo's iOS CLAUDE.md names the scheme, configuration and simulator. Use those. The values below are placeholders.

## Setup

```bash
OUT=${TMPDIR:-/tmp}/verify/<run-id>; mkdir -p "$OUT"
[ -f project.yml ] && xcodegen generate          # when the project is generated
xcrun simctl list devices available              # pick the device the repo names
DEV="iPhone 17"
xcrun simctl boot "$DEV" 2>/dev/null; xcrun simctl bootstatus "$DEV" -b
xcrun simctl status_bar booted override --time 9:41 --batteryLevel 100   # stable screenshots
```

If the named device does not exist but its runtime does: `xcrun simctl create "$DEV" "$DEV"`. If no iOS runtime exists: report UNVERIFIED and point to `xcodebuild -downloadPlatform iOS`.

## Build, install, launch

```bash
xcodebuild -scheme <Scheme> -configuration <Config> \
  -destination "platform=iOS Simulator,name=$DEV" \
  -derivedDataPath "$OUT/dd" build | tail -20
APP=$(ls -d "$OUT"/dd/Build/Products/*-iphonesimulator/*.app | head -1)
BUNDLE=$(/usr/libexec/PlistBuddy -c 'Print CFBundleIdentifier' "$APP/Info.plist")
xcrun simctl install booted "$APP"
xcrun simctl launch booted "$BUNDLE" [launch args]
xcrun simctl io booted screenshot "$OUT/ios-<feature>.png"
```

`simctl` cannot tap or type. Drive UI through XCUITest.

## Record
Start before launching the app (or before the UI test runs), stop after the last assertion:
```bash
xcrun simctl io booted recordVideo --codec=h264 --force "$OUT/ios-after.mp4" & REC=$!
# ... launch / run the UI test ...
kill -INT $REC; wait $REC   # SIGINT finalises the file; kill -9 leaves it unplayable
```

## Driving and asserting: XCUITest

1. Find the UI test that covers the feature (feature map `ios:` line, or grep the `*UITests` target).
2. Run just that test:
   ```bash
   xcodebuild test -scheme <Scheme> -configuration <Config> \
     -destination "platform=iOS Simulator,name=$DEV" \
     -only-testing:<UITestTarget>/<TestClass> \
     -resultBundlePath "$OUT/ios.xcresult" | tail -30
   ```
3. No test covers the changed behaviour: write one in the repo's UI test target, following the existing tests' style. It is part of the change, so tell the user. Add `XCTAttachment(screenshot: XCUIScreen.main.screenshot())` with `lifetime = .keepAlways` at the proof points.
4. Pull the screenshots out of the result: `xcrun xcresulttool export attachments --path "$OUT/ios.xcresult" --output-path "$OUT/ios-attachments"`. If that subcommand is missing on this Xcode, open the `.xcresult` in Xcode, or rely on `simctl io` screenshots taken after the test.

## Other states

- Dark mode: `xcrun simctl ui booted appearance dark`
- Deep link: `xcrun simctl openurl booted "<scheme>://path"`
- Push: `xcrun simctl push booted "$BUNDLE" payload.apns`
- Logs and crashes: `xcrun simctl spawn booted log show --last 5m --predicate "process == \"<AppName>\"" | tail -50`
- Reset state: `xcrun simctl uninstall booted "$BUNDLE"`, then reinstall

## Clean up

`xcrun simctl shutdown "$DEV"`, but only if this run booted it.
