# Android app

The Android app is the editor over Bluetooth, for a pedal that already has HyperRig. From 1.1.0 on, the app, the firmware and the Windows program of one version are released together: use the app of the release your pedal has.

## What it does, and what it does not

| It does | It does not |
|---|---|
| Edit the pedal over Bluetooth, as the desktop editor does | Install, update or restore firmware: that is the Windows program's |
| Browse TONE3000 and Browse Patchstorage | Connect over USB |
| Save presets and backups through Android's document picker | Play music: that is [Bluetooth audio](bluetooth-audio.md), in the phone's own settings |
| Find the pedal again after a lost connection | **Level volumes**: it needs the desktop editor over USB |

## What you need

- Android 7.0 or newer, with an up-to-date Android System WebView.
- A pedal that already runs the HyperRig firmware of the app's release. Install or update it with the Windows program first ([first run](first-run.md), [updating](updating.md)).
- For signing in to TONE3000, a browser that supports Android Custom Tabs.

## Install and connect

1. From the project's [releases](https://github.com/danmigdev/hyperrig/releases), download `HyperRig-<version>-Android.apk` and compare it with `SHA256SUMS` of the same release. Open it with Android's normal installation flow.
2. Turn Bluetooth on. Open HyperRig, tap **Connect** and grant the nearby-devices permission it asks for. Android 11 and older may also ask for the location permission for Bluetooth discovery; HyperRig reports no location.
3. Hold A and B on the pedal for three seconds when pairing is needed, choose your pedal and follow the prompt that lets the app edit ([the editor over Bluetooth](bluetooth-editor.md#unlock-editing)).
4. Use Android's document picker for exports and backups. Keep a backup you have checked before you replace or restore what is on the pedal.

A pedal that [started without Bluetooth](bluetooth-editor.md#a-pedal-without-bluetooth) is not found by the app: hold A and B on it for three seconds and let go, and it restarts with Bluetooth, its lights pulsing blue for one minute.

## Files on Android

- A save is done when the place you chose has accepted and closed the file. A save that was cancelled or failed is not shown as done, and does not allow a restore that needed a backup first.
- An export is at most 4 MiB.
- The app asks for no broad storage permission.

## Updates of the app

An official app cannot replace a development build that was signed with another key: keep what you need of that build's own data, then remove it first. Updates signed with the same release key install over the official app. What is on the pedal and what the app keeps are separate.

## Privacy

The app has no telemetry and uploads no reports. It asks TONE3000 and Patchstorage for something only when you browse them; TONE3000 account tokens stay in memory and are gone when the app ends, while the browser's own sign-in may stay. Reporting an issue opens GitHub, where you look at it and send it yourself.

## What was checked

::: tried
The app was checked offline, and for 1.0.0 on an emulator: starting, browsing and downloading from Patchstorage, saving a file and cancelling a save, and the start of the TONE3000 sign-in. These are not tests of the radio. The app of this version was not tried with a phone and a pedal; a completed TONE3000 sign-in was not covered either. The exact scope is in the project's [Android guide](https://github.com/danmigdev/hyperrig/blob/main/app/android/README.md).
:::

There is no app for iPhone and iPad yet.
