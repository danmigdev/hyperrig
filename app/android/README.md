# HyperRig for Android

Android 1.4.0 (`versionCode` 1040001) is an editor over BLE for a pedal that has HyperRig firmware 1.4.0.
The app plays no music and does not install firmware; USB transport is not supported. From 1.1.0 the app is part of the same
release as the firmware and the Windows program. What was checked for it is documented below, separately from physical
BLE/audio testing.

The signed APK is [HyperRig-1.4.0-Android.apk](https://github.com/danmigdev/hyperrig/releases/download/v1.4.0/HyperRig-1.4.0-Android.apk),
with `SHA256SUMS` and `provenance.json` in release `v1.4.0`, beside the Windows program and the firmware. The app 1.0.0, for
firmware 0.9.0, stays in [v1.0.0](https://github.com/danmigdev/hyperrig/releases/tag/v1.0.0).

## Install and connect

Android 7.0 (API 24) or newer is required, with an up-to-date Android System WebView. TONE3000 sign-in needs a browser supporting
Android Custom Tabs. The pedal must already run HyperRig firmware 1.4.0; use the Windows installer for firmware installation, update or recovery.

1. Download the signed APK and compare it with `SHA256SUMS` from the same release. Open it using Android's normal installation flow.
2. Turn Bluetooth on. Open HyperRig, tap Connect and grant the requested nearby-device permission. Android 11 and older may also request
   location permission for Bluetooth discovery; no location reporting is added by HyperRig.
3. Hold A and B on the pedal for three seconds when pairing is needed, select the intended pedal and follow the editing-authorization prompt.
4. Use Android's document picker for exports and backups. Keep a verified backup before replacing or restoring existing pedal data.

An official APK cannot replace a development APK signed by a different key. Preserve any needed app-local data before removing an old
unofficial/debug build. Updates signed by the same release key can be installed over the official app; app and pedal storage are separate.

## Versions and provenance

`release.json` has the Android `version` and `version_code` and the `editor_version` the app is built for. From 1.1.0 the three
belong to one release: the app's version and the editor's are the release's. Keep the checked editor bundle and its firmware
unchanged; Android-specific adaptations create new assets instead.

Increase `version_code` for every distributed APK, including betas, even when the version name stays the same. 1.0.0 used
1000001, 1.1.0 uses 1010001, 1.1.1 uses 1010101, 1.2.0 uses 1020001, 1.3.0 uses 1030001 and 1.4.0 uses 1040001; `--version-code` supplies an explicit later revision without changing the source configuration.
Codes must be integers from 1 to 2100000000. Do not reuse a code or lower it relative to an installed release.

The APK contains `assets/public/android-build.json`, recording the app identity, original firmware/build identity, checked bundle hash,
editor revision, builder/native-source hashes and derived web/license hashes. The builder checks these assets, the native BLE plugin declaration,
application ID, version name/code, backup policy and debuggable state. A release check also verifies the expected signing certificate.
`apk-check.json` beside a successful build records the APK hash and explicitly does not claim device testing.

The complete native runtime inventory is [native-dependencies.json](native-dependencies.json), with exact versions, archive hashes,
origins and licensing evidence; [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) carries the required texts. It covers the resolved
release runtime, not build tools or the device's WebView implementation. Dependency changes require a fresh inventory and notice review.

## Prepare and build locally

Prerequisites: Python 3.12, Node.js 22 or newer, JDK 21 selected through `JAVA_HOME`, Android SDK platform 36 and build-tools 36.0.0.
Set `ANDROID_HOME` or `ANDROID_SDK_ROOT` to the SDK. Run these commands from the repository root, replacing uppercase placeholders
with local paths; no credentials belong in the commands. The checked editor bundle must match `editor_version` in `release.json`.
Use the extracted `editor/` from [HyperRig-0.9.0-editor.zip](https://github.com/danmigdev/hyperrig/releases/download/v0.9.0/HyperRig-0.9.0-editor.zip),
verified against that release's checksums. Extract downloaded archives into a new directory and do not run tools from inside it.
The build uses the repository's Gradle wrapper and locked npm dependencies; npm lifecycle scripts and automatic audit uploads are disabled.

The normal build command prepares the derived assets, installs dependencies, synchronizes the Android project, runs Gradle and checks
the APK. For asset-only inspection, the existing Python `prepare` API can also be called from the CLI without compiling or signing:

```text
python -c "from pathlib import Path; from tools import build_android_editor as a; a.prepare(Path('PATH_TO_CHECKED_EDITOR'), Path('build/android-prepared'), a.tone_key(Path('PATH_TO_PUBLISHABLE_KEY')), version_code=1000001)"
```

This produces a debug-mode staging tree, not an APK or a release check. Do not reuse this output directory for the full build.

### Local debug build

```text
python tools/build_android_editor.py --bundle PATH_TO_CHECKED_EDITOR --output build/android-debug --version-code 1000001 --tone3000-key PATH_TO_PUBLISHABLE_KEY
```

The inspected debug APK is `build/android-debug/HyperRig-1.0.0-debug.apk`; Gradle's intermediate APK remains below `android/app/build`.
The output directory must be new and under this checkout's `build/`. This command does not install an APK or contact a pedal.

Debug APKs use a development signing identity and are not official releases. A differently signed release cannot update them in place;
preserve any needed app-local data before uninstalling a debug app. Pedal data and app-local data are separate.

## External release signing

A release build fails before dependency installation unless all of these environment variables are configured:

| Variable | Value |
| --- | --- |
| `HYPERRIG_ANDROID_KEYSTORE` | Existing keystore outside the Android source and output trees; keep it outside Git. |
| `HYPERRIG_ANDROID_KEY_ALIAS` | Alias of the release key. |
| `HYPERRIG_ANDROID_STORE_PASSWORD` | Keystore password, supplied securely through the environment. |
| `HYPERRIG_ANDROID_KEY_PASSWORD` | Key password, supplied securely through the environment. |
| `HYPERRIG_ANDROID_SIGNER_SHA256` | Expected certificate SHA-256 fingerprint, not a private key. |

Stable release signing is necessary even for GitHub APK distribution without an app store. Reuse the existing private release key;
do not generate a replacement for this release. Do not put passwords in command arguments, checked-in files, logs or this document.
Keep the release key backed up securely: losing or changing it breaks the normal Android update path. No production key is generated
automatically by the builder. Secret service keys, account tokens, signing keys and passwords must never be embedded in the APK or Git.

```text
python tools/build_android_editor.py --bundle PATH_TO_CHECKED_EDITOR --output build/android-release --release --version-code 1000001 --tone3000-key PATH_TO_PUBLISHABLE_KEY
```

Dependency installers and Gradle do not receive the signing variables. Gradle produces an unsigned non-debuggable APK; the builder
checks its contents and alignment before invoking the SDK's signer separately, with password environment references rather than values
in arguments. The signed output is `build/android-release/HyperRig-1.0.0-release.apk`. Its signature must match the configured fingerprint.
Building or checking an APK does not publish it. Store distribution remains a separate decision.

## Android-specific behavior

- Native BLE recovery must use the normal connection/authorization handshake, bounded same-device retries and cleanup of failed sessions.
  App resume is a reconciliation point, not a promise of uninterrupted operation while Android suspends the app.
- File exports use Android's document picker. A successful save means the selected provider accepted and closed the write; cancellation
  or failure must not display success or permit a restore that required a pre-restore backup. No broad storage permission is requested.
- Exports are limited to 4 MiB of UTF-8 data. Provider errors can leave an incomplete document and are reported as failures.
- Level volumes requires the desktop editor over USB and is disabled in Android. The BLE command policy is not widened to support it.
- Test real document providers, permissions, pairing, foreground/background recovery and interrupted operations before release.

## A Raspberry Pi with HyperRig

In development for 1.5.0. The app reaches a Raspberry Pi with HyperRig (`platform/rpi`) over the phone's own network, with
nothing to type: Connect looks for a Pi first and takes the one that answers (the one used last when there are several), and
goes to Bluetooth when none answers. The looking is the desktop program's: the app's own plugin (`PiFindPlugin`, with
`ACCESS_NETWORK_STATE` to name the phone's networks) sends one datagram "HRPI?" to every machine of each network and to the
address of the Pi used last, and lists what answers as the service does. "Use a pedal over Bluetooth" in the header's menu
keeps the pedal as the choice until a Pi is chosen there again. When no Pi answers (a network that lets no datagram to all
through), the box that asks to connect offers to type the Pi's name or address, and its key where the Pi asks for one. The page
opens a WebSocket to the Pi's service (port 5156, path `/hyperrig`) and shows the key's mark when there is one, as the desktop
program does over its own connection; the Pi's place and any key are kept in the app's storage, which is not backed up. The app
does not install HyperRig on a Pi: the desktop program does.

For that the web view may connect without TLS (`res/xml/network_security_config.xml`, `allowMixedContent` in
`capacitor.config.json`); the builder checks both. The app fetches nothing else that way: its sites go through its own plugin,
which asks for HTTPS. Tried in the dedicated test emulator (Android 16) with a debug build against a Raspberry Pi 4: a wrong
key is refused, the right one connects, the chain and the Pi's own settings are read, and Bluetooth is the transport again
after "Use a pedal". Later, with the Pi open: the plugin finds the Pi by its address (the emulator's own network has no Pi, so a
datagram to all of it finds none there), and Connect with nothing typed connects to the Pi the plugin names. Not tried on a
phone: finding a Pi with the datagram to all of a Wi-Fi network needs one.

## TONE3000 and Patchstorage

Both Android integrations are implemented and required for release 1.0.0. Pass `--tone3000-key PATH_TO_PUBLISHABLE_KEY` to both build
and check. Only a publishable key (`t3k_pub_...`) is accepted; secret keys are refused. The existing publishable key is intentionally
included in the APK, but its source file stays outside Git. A debug build can omit it for isolated development; release build/check
refuses to proceed without it. Patchstorage's public HyperRig platform is included by the Android adapter.

The mobile TONE3000 Select flow uses OAuth with PKCE in Chrome Custom Tabs and `com.hyperrig.editor://tone3000/callback`; this redirect
URI must be allowed for the key if its client has a redirect allowlist. Account tokens remain in memory and disappear when the app
process ends; browser sign-in may persist. A successful offline adapter test does not validate the live login flow.

Both services use the native `ServiceHttp` bridge, not `CapacitorHttp`. Response bodies are bounded in native code before delivery to
the web editor, with service-specific request validation. Network, authorization, oversized-response and malformed-content failures
must be visible without importing incomplete data. Browsing these services is optional during use, but both must be enabled in the
release APK. There is no telemetry or automatic report upload; issue reporting opens GitHub for review and manual submission.

## Checks

For bundle-dependent adapter tests, set `HYPERRIG_ANDROID_TEST_BUNDLE` to the checked editor bundle root. When it is unavailable, those
integration cases report explicit skips; independent bridge/runtime tests still run. A local development-worktree fallback is optional.

For example, set the bundle path in PowerShell before the test commands:

```powershell
$env:HYPERRIG_ANDROID_TEST_BUNDLE = 'PATH_TO_CHECKED_EDITOR'
```

```text
python tools/build_android_editor.py --bundle PATH_TO_CHECKED_EDITOR --check PATH_TO_DEBUG_APK --version-code 1000001 --tone3000-key PATH_TO_PUBLISHABLE_KEY
python tools/build_android_editor.py --bundle PATH_TO_CHECKED_EDITOR --check PATH_TO_RELEASE_APK --release --version-code 1000001 --tone3000-key PATH_TO_PUBLISHABLE_KEY --signer-sha256 EXPECTED_CERTIFICATE_SHA256
python -m unittest tests.test_android_builder tests.test_android_ble_adapter tests.test_android_files_adapter tests.test_android_patchstorage_adapter
node app/android/test-tone3000.cjs
node app/android/test-patchstorage-mobile.cjs
node app/android/test-files-mobile.cjs
node app/android/test-ble-mobile.cjs
```

Checking a release needs only the public certificate fingerprint, not the private signing key or its passwords. Use the same editor
bundle, source adapters, version code and TONE3000 selection as the build being checked. Offline mocked tests do not establish radio,
physical audio or real document-provider behavior. Real-phone tests and publication require their own approval.

### Native and manual checks

After the debug build has staged and synchronized the native project, run its local Java tests with the staged wrapper.
From the repository root on Windows:

```text
build/android-debug/android/gradlew.bat -p build/android-debug/android :app:testDebugUnitTest --console plain --no-daemon
```

On Linux/macOS, use `./build/android-debug/android/gradlew` with the same arguments. These tests include the native bounded-response
reader; a JVM pass does not establish Android lifecycle, radio or document-provider behavior.

Use an explicitly selected emulator for UI checks; install and launch only when authorized. With Android platform-tools on `PATH`:

```text
adb -s EMULATOR_SERIAL install -r PATH_TO_DEBUG_APK
adb -s EMULATOR_SERIAL shell am start -n com.hyperrig.editor/.MainActivity
```

Check startup, navigation at phone widths, permission denial, service error messages, document-picker cancellation and app resume.
Check native `ServiceHttp` rejection of oversized responses, and export success/failure through the Storage Access Framework (SAF).
On an authorized real phone, separately check BLE discovery, editing authorization, disconnect/reconnect, foreground/background recovery,
interrupted operations, export to real document providers, and a complete TONE3000 account sign-in/selection roundtrip. Check
Patchstorage listing, preset download, preview and save. Record device/Android versions and the exact APK hash with each result,
without publishing device identifiers or account information. Emulator results are not physical BLE or audio results.

Validation for 1.1.0: with the editor bundle of 1.1.0, the 37 tests of the Android builder and of the three adapters and the
128 Node mobile cases passed, and the signed APK passed the builder's check of its contents, version, `versionCode` and
certificate. The emulator checks below were not repeated for 1.1.0, and the app was not tried with a phone and a pedal that
has firmware 1.1.0. These are offline checks: they say nothing of the radio.

Validation for 1.0.0: 281 Python tests and 339 subtests passed, with two fixture-dependent skips; 128 Node mobile cases and
12 native JVM tests passed. Android lint completed without errors (19 warnings). A fresh Android 16 emulator passed native startup,
service registration, request rejection/size bounds, live Patchstorage listing/details/preset download with attribution, an actual
SAF export independently retrieved from Downloads, save cancellation, and TONE3000 browser launch plus its matching-state cancellation
callback. Two consecutive flows without restarting the app also verified that document saving works after the browser return.
The public TONE3000 authorization route also reached sign-in. A completed account-login/selection roundtrip and physical
phone-to-pedal BLE/audio were not validated by these checks. Those limits are not replaced by the emulator or mocked tests.

## Release assets

From 1.1.0 the app is added to the draft of the release it belongs to, as
[Building a release](../../docs/RELEASE_BUILD.md#the-android-app-of-a-release) describes: it is built from that release's editor
archive, signed where the key is, and `tools/build_product_release.py android` checks it and puts it beside the other files as
`HyperRig-X.Y.Z-Android.apk`, with the release's `provenance.json` and `SHA256SUMS` written again. The record has the app's
version and code, the hash of the APK and of its embedded `android-build.json`, the hash of the editor bundle it was built
from and the public fingerprint of the signing certificate. Do not copy private paths, credentials or account data into public
provenance. `apk-check.json` records an artifact check, not hardware qualification. Building, checking or preparing these files
does not publish them.
