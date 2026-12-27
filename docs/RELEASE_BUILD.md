# Building a release

Implement common features across all supported devices in the same release. Share the
editor controls and audio processing wherever possible. Keep differences in the device
adapters for hardware, transport and storage. Check each common control on both the
TANK-MINI mono input and the Pi instrument inputs before packaging. Only present
independent physical input routing on hardware with separate inputs.

From 1.1.0 a release is one version of everything: the firmware and the loader, the Windows program with the
editor, and the Android app. The workflow builds all of it but the app, which is signed on the computer that holds
its key and added to the draft ([the Android app of a release](#the-android-app-of-a-release)). The firmware is
the one with Bluetooth audio, compiled from the commit and from the AC79 SDK's libraries
([the firmware with Bluetooth audio](#the-firmware-with-bluetooth-audio)); 1.1.0 shipped it as a sealed input
([the sealed firmware of 1.1.0](#the-sealed-firmware-of-110)). The app-only release of Android 1.0.0, for firmware
0.9.0, is described [at the end](#android-app-only-100) as it was made.

## Firmware and Windows

[`tools/build_product_release.py`](../tools/build_product_release.py) makes a release of
HyperRig for the TANK-MINI from a commit; the workflow
[Build release artifacts](https://github.com/danmigdev/hyperrig/actions/workflows/release.yml)
does the same on GitHub. Neither publishes anything. Both refuse a tree with changes and a
version that is not the one in
[`firmware/ultrarig/mini/product/VERSION`](../firmware/ultrarig/mini/product/VERSION).

## What is made

| File | What it is |
|---|---|
| `HyperRig-X.Y.Z-Windows-x64.zip` | The program: the editor, the installer, and in it the firmwares and the loader |
| `HyperRig-X.Y.Z-firmware.zip` | The firmwares and the loader by themselves, with their records and licences |
| `HyperRig-X.Y.Z-editor.zip` | The editor's checked bundle (`editor/`, with `bundle.json`), byte for byte the editor in the program: what `tools/build_android_editor.py --bundle` takes |
| `HyperRig-X.Y.Z-guide.zip` | The guide's site, made of `docs/guide`: plain pages that open from `index.html` without a network ([the guide](#the-guide)) |
| `HyperRig-X.Y.Z-Android.apk` | The Android app of the same version, signed; added to the draft after the workflow |
| `HyperRig-X.Y.Z-RaspberryPi.tar.gz` | With `rpi` in the lock (from 1.5.0): HyperRig for a Raspberry Pi 4 with a Pisound, the package that the program carries and installs ([HyperRig for a Raspberry Pi](#hyperrig-for-a-raspberry-pi)) |
| `provenance.json` | The commit, the inputs, the checksums of the firmware, the loader and the archives |
| `SHA256SUMS`, `NOTES.md` | Checksums of the files above, and the text of the release |

From 1.3.0 a release has one firmware again, the one with Bluetooth audio (`firmware/`, `image.bin`):
`release/product.lock.json` says `one_firmware` in its `bluetooth` entry, `parts` builds it twice with
`tools/build_mini_bt_image.py`, and builds the product build without the Bluetooth parts once, to keep it
buildable, without shipping it.

In 1.1.1 and 1.2.0 a release had two firmwares, and the installer asked which to put on the pedal: HyperRig, the
product build (`firmware/` in the parts and in the firmware archive, `image.bin` in the program), and HyperRig
with Bluetooth audio (`firmware-bt/`, `image-bt.bin`). The program's `installer/firmware/firmware.json` lists them
as `variants`, each with its build, its checksum and what it means for the person; the editor takes either as its
own.

The firmwares and the loader are compiled from the source of the commit, twice: both times must
give the same bytes. The application without the product option must still be the MINI v4 area,
byte for byte: that shows that nothing of its tree was changed outside the option. The
same commit gives the same firmware and loader on Windows with WSL and on a fresh Linux clone.

## HyperRig for a Raspberry Pi

With an entry `rpi` in `release/product.lock.json`, `parts` makes HyperRig for a Raspberry Pi of the release's
own firmware, after the editor:

1. `tools/lift_base_pedal.py` translates the firmware's application (`firmware/link/app.elf`) to C.
2. The Pi's service (`platform/rpi`) is built with that C for a Raspberry Pi, twice, each time with an empty
   cache of its own; both must give the same bytes. The compiler is Zig's `zig cc` and the ALSA library of
   Debian 13 for arm64, as `tools/rpi_toolchain.py` pins them (each file by its SHA-256); `fetch` fetches
   them into `build/rpi-toolchain` when the lock has the entry. On Windows the build runs in WSL.
3. `tools/package_rpi.py` makes the package: the service, the pedal's memory, the setup script, the
   application's licence and notice.

The translated C is the application's code in another form and is not kept in the parts. `finish` gives the
package to `tools/build_desktop_editor.py --rpi`, so that the program installs it from its box, and attaches it
as `HyperRig-X.Y.Z-RaspberryPi.tar.gz`; `verify` wants the attached package, the one the program carries and
the parts' record to be the same. A lock without the entry makes a release as before.

To check the Windows program from these parts, pass `--rpi build/release-parts/rpi/hyperrig-rpi.tar.gz` to
`tools/run_checks.py`. The workflow does this when the package is present and compares the rebuilt program
with the Windows archive file by file.

On a Windows PC with WSL the step was run on a firmware build of 1.4.0-dev.6: the two builds were the same,
and a service built so ran on a Raspberry Pi 4 as the one built on the Pi did.

## The firmware with Bluetooth audio

[`tools/build_mini_bt_image.py`](../tools/build_mini_bt_image.py) builds it; `parts` runs it twice and compares the
areas. What it is made from:

- its application tree, [`firmware/ultrarig/bt`](../firmware/ultrarig/bt/README.md), beside the tree of the other
  targets, with its link scripts and the application symbols the Bluetooth parts call;
- the product C of `firmware/ultrarig/mini`, compiled for size, with the stored Classic pairings, the console word
  `BTAUDIO` and the BLE commands through the Bluetooth parts;
- the audio path and the Bluetooth parts' application side, [`firmware/mini_bt_audio`](../firmware/mini_bt_audio/README.md),
  and the SBC decoder of Bluedroid, [`third_party/bluedroid-sbc`](../third_party/bluedroid-sbc/README.md);
- the Bluetooth controller and host of JieLi's AC79 SDK V1.2.13: seven of its libraries, which hold LLVM bitcode,
  pinned by URL, size and SHA-256 at one commit of the SDK's public repository
  ([`release/ac79-sdk.lock.json`](../release/ac79-sdk.lock.json)). [`tools/mini_bt_sdk.py`](../tools/mini_bt_sdk.py)
  links them with HyperRig's Bluetooth application in one LTO link, applies
  [`firmware/mini_bt_audio/sdk/runtime.patch`](../firmware/mini_bt_audio/sdk/README.md) to the result (the SDK's
  code on the application's own services and data), compiles it for size and links it with the small objects that
  join it to the application;
- the RAM image stored as LZMA against the firmware's own flash bytes, with the start-up's decoder of
  [`firmware/mini_bt_audio/unpack`](../firmware/mini_bt_audio/unpack/README.md) ([`tools/mini_bt_pack.py`](../tools/mini_bt_pack.py)).
  The stream's own end is among the bytes it is made against, so the builder links and packs until the stream stays
  the same. When two lengths give each other instead, it moves the stored image on by four empty bytes and goes on;
  the manifest says so (`ram_pack.shift_bytes`, 0 for a build that needed none). The same sources take the same
  way, so two builds of them are still the same bytes.

JieLi's `ld` makes the link; pi32v2-isa's linker does not place this one as JieLi's does. The build id is over every
source of the build and the SDK's lock. Up to commit `9ec7bae` the build gave the application of 1.1.0 byte for byte,
apart from the build id it says and the checksums over it. Since then the SDK's log and print functions are made empty
in the linked IR, so their calls and texts are left out, the Classic link's send pool is 2,048 bytes instead of 6,144,
and the Bluetooth parts are linked without debugging information: about 10.8 KB more of the heap for the pedal.
From 1.2.0 all of the Bluetooth parts' code and constants run from flash, as the SDK lays them out for a chip without
SDRAM, and only their data is in RAM: about 58.7 KB more of the heap. The area of this firmware may fill the application
partition widened up to `0xB5000` (`widened_partition_bytes` in `firmware/ultrarig/mini/area.json`); on a pedal, the
installer widens the partition once with loader 023 ([the installer](INSTALLER.md#the-widened-partition-since-120)) and
checks that what the firmware uses fits it.

The battery runs on it with `--firmware` (the workflow's job `checks`, in its shards for this firmware); without `--firmware` the battery
builds and checks the product firmware. The checks model the application of the product build without Bluetooth audio, and a few
of their rows do not hold on this firmware: [`tools/run_checks.py`](../tools/run_checks.py) names each with why
(`BLUETOOTH_FIRMWARE`: two rows of the Bluetooth controllers' check about Forget, the rows of the capture switch that
compare the engine's memory byte by byte, and the rows that compare the time Swell and the harmonizer take with what
the firmware counts for them, which they exceed by about one percent because this firmware's own code is compiled
for size). On this firmware such a check holds only when it ran to its end and no other row failed, and the run's
summary lists the rows; on any other firmware nothing is excused.

The program is not signed. The checksums say that a file is whole, not who made it.

## The sealed firmware of 1.1.0

When 1.1.0 was released, its Bluetooth parts and the way they are linked into the application were not in the
repository yet. Its firmware was built outside it, and the release took it as a sealed input, as it takes the
editor's base. The tool keeps that way for a lock that names a sealed firmware:

- [`release/mini-firmware.lock.json`](../release/mini-firmware.lock.json) pins the archive
  `HyperRig-MINI-firmware-1.1.0-inputs-01.zip`, an asset of the draft release `build-inputs-mini-firmware-1.1.0`, by
  its SHA-256 and by the SHA-256 of each file in it. `release/product.lock.json` names that lock under `firmware`.
- [`tools/seal_mini_firmware.py`](../tools/seal_mini_firmware.py) made the archive from the built firmware and checks
  it: the application area is this commit's packaging of the linked application, the RAM image is the one of the
  link, the version and the build id are in the image, and no file names a path of the computer it was built on.
  The record of a sealed firmware (`build-manifest.json`) names no file of its build; it has one digest over them.
- `parts` checks the unpacked input again, against its pins and with the same checks, before anything uses it. It
  still builds the firmware of the commit twice and compares the two. `parts.json` and `provenance.json` say
  which firmware is in the release (`firmware_sealed`) and which was only built (`firmware_of_the_commit`).
- The battery runs on the sealed firmware with the same excused rows as on the firmware with Bluetooth audio.

For 1.1.0 "the same commit gives the same firmware" held for the firmware of the commit, not for the one that was
shipped: that one was the same because it was pinned. The lock no longer names it: the firmware of a release is
compiled from its commit again.

To seal a built firmware (a folder with `hyperrig-mini.app-area.bin`, `build-manifest.json`, `app.bin`,
`ram-image.bin` and `link/app.elf`), then attach the archive to a draft release and commit the lock:

```
python -B tools/seal_mini_firmware.py seal --firmware FOLDER --output build/sealed --asset NAME.zip --tag TAG
python -B tools/seal_mini_firmware.py check --firmware build/sealed-firmware --version X.Y.Z
```

## What it is made from

[`release/product.lock.json`](../release/product.lock.json) pins everything that is not in the
repository; `fetch` downloads it and checks it, and checks what is there already:

- JieLi's compiler for pi32v2 (the archive by its SHA-256);
- [pi32v2-isa](https://github.com/jvitkauskas/pi32v2-isa), the assembler and the linker, and
  [m-bootloader](https://github.com/jvitkauskas/m-bootloader), the form of a stored loader
  (by commit);
- the editor's base, sealed in `HyperRig-MINI-v4-inputs-02.zip`, an asset of the draft release
  `build-inputs-mini-v4-02` (by SHA-256, file by file:
  [`release/mini-v4-inputs.lock.json`](../release/mini-v4-inputs.lock.json));
- Electron (by SHA-256, in `tools/build_desktop_editor.py`);
- the AC79 SDK's libraries for the Bluetooth parts (by URL at one commit, size and SHA-256:
  [`release/ac79-sdk.lock.json`](../release/ac79-sdk.lock.json)); only `parts` fetches them;
- for 1.1.0 only, the sealed firmware (by SHA-256, file by file:
  [`release/mini-firmware.lock.json`](../release/mini-firmware.lock.json)).

No stock firmware, device dump, preset or signing key is among them. The notices that go with the
files are [`release/NOTICE.md`](../release/NOTICE.md) and the texts it names; the builder refuses a
notice that names what is not there.

TONE3000's publishable key is not in the repository: `--tone3000-key FILE`, or the secret
`TONE3000_PUBLISHABLE_KEY` of the workflow. Without it the program has no Browse TONE3000.
HyperRig's platform on Patchstorage is public and is in the builder (`PATCHSTORAGE`): the program of a
release always has Browse Patchstorage.

## Here

On Windows, with WSL (Ubuntu) and its `gcc`, Node.js, and Microsoft Edge for the checks:

```
python -m pip install pyelftools==0.33 pillow==12.1.0 pefile==2024.8.26 numpy==2.4.2 websocket-client pytest
python -B tools/build_product_release.py fetch --editor-base HyperRig-MINI-v4-inputs-02.zip
python -B tools/build_product_release.py parts --version 0.3.0 --output build/release-parts
python -B tools/build_product_release.py finish --version 0.3.0 --parts build/release-parts --output build/release-0.3.0 --tone3000-key FILE
python -B tools/build_product_release.py verify --output build/release-0.3.0
```

Before a release the checks are run by a person, and the tests:

```
python -B tools/check_mini_panel.py build/release-parts/firmware
python -B tools/check_mini_scenes.py build/release-parts/firmware
python -B tools/check_mini_midi.py build/release-parts/firmware
python -B tools/check_mini_midi_map.py build/release-parts/firmware
python -B tools/check_mini_usb.py build/release-parts/firmware
python -B tools/check_mini_transports.py build/release-parts/firmware
python -B tools/check_mini_ble_central.py build/release-parts/firmware
python -B tools/check_mini_ble_controllers.py build/release-parts/firmware
python -B tools/check_mini_profiles.py build/release-parts/firmware
python -B tools/check_mini_uac.py build/release-parts/firmware
python -B tools/check_mini_library.py build/release-parts/firmware
python -B tools/check_mini_tuner.py build/release-parts/firmware
python -B tools/check_mini_swap.py build/release-parts/firmware
python -B tools/check_mini_scene_captures.py build/release-parts/firmware
python -B tools/check_mini_air.py build/release-parts/firmware
python -B tools/check_mini_ramp.py build/release-parts/firmware
python -B tools/check_mini_custom_pairs.py build/release-parts/firmware
python -B tools/check_mini_own.py build/release-parts/firmware
python -B tools/check_mini_features.py build/release-parts/firmware
python -B tools/check_mini_records.py build/release-parts/firmware
python -B tools/check_mini_cab.py build/release-parts/firmware
python -B tools/check_mini_globals.py build/release-parts/firmware
python -B tools/check_mini_effect_block.py build/release-parts/firmware
python -B tools/check_mini_effects.py build/release-parts/firmware
python -B tools/check_mini_harmonizer.py build/release-parts/firmware
python -B tools/check_mini_embedded_capture.py build/release-parts/firmware
python -B tools/check_mini_entry_guard.py build/release-parts/firmware
python -B tools/check_mini_boot_guard.py build/release-parts/firmware
python -B tools/check_mini_loudness.py build/release-parts/firmware
python -B tools/check_mini_parametric.py build/release-parts/firmware
python -B tools/check_mini_places.py build/release-parts/firmware
python -B tools/check_mini_replace.py build/release-parts/firmware
python -B tools/check_mini_modlevel.py build/release-parts/firmware
python -B tools/check_mini_stage_target.py build/release-parts/loader
python -B tools/check_installer.py build/release-parts/loader
python -B tools/check_mini_boot.py build/release-parts/loader --package TANK-MINI-009.fwsc --package TANK-MINI-011.fwsc
python -B tools/build_desktop_editor.py --bundle build/release-parts/editor --output build/program --firmware build/release-parts/firmware --loader build/release-parts/loader
python -B tools/check_mini_dev_editor.py --bundle build/release-parts/editor --output build/CHECK-01
python -B tools/check_desktop_editor.py --program build/program --output build/CHECK-02
python -B tools/check_desktop_installer.py --program build/program --loader build/release-parts/loader --output build/CHECK-03
python -B -m pytest -q tests
```

The same battery, with the builds, in one command that runs again only what an input of it changed
(`tools/run_checks.py`; the inputs of each step are what it read, as `tools/check_trace.py` records them, and a
pass is reused only while each of them has the same SHA-256; a failure never is):

```
python -B tools/run_checks.py                     # everything, reusing what still holds
python -B tools/run_checks.py --only 'fw:*' pytest   # some steps, and the builds they need
python -B tools/run_checks.py --fresh             # nothing reused
python -B tools/run_checks.py --only 'fw:*' --shard 1/2   # the first of two shares of about the same time
```

A pass says where it held (the workflow run and commit, or the commit checked out), and the run's
`build/rc/summary.json` says it for each pass that was reused. On the firmware with Bluetooth audio, a pass with the
rows named for it is reused only while those rows are still named, and the summary lists them again.

The page check runs in parts (`--parts`), one page after another or several at once (`--jobs`); with one job it
is the one sequence it always was.

The installer checks compile a pipe-based host simulator. On Windows they use native GCC when it is on `PATH`, or WSL's
Ubuntu otherwise. Windows CI provides native GCC, so these checks do not require a Linux distribution there. This host helper
is not part of the loader installed on the pedal.

They run the built bytes in a simulator and the program with a simulated pedal. They are no test
of a pedal, and say nothing of the sound. `check_mini_boot.py` runs the stock firmware's update service and the
bootloader from the person's own copies of M-VAVE's update packages for 009 and 011, which are
not in the repository.

The picture of the editor in the README is made again from the release's program, with the same
simulated pedal, so that it shows what only the program has (Browse Patchstorage), and put into
`docs/images/` after a look; the installer's is `2-ready.png` of the installer's check:

```
python -B tools/make_screenshots.py --bundle build/release-parts/editor --program build/program --output build/screenshots
```

## On GitHub

**Actions > Build release artifacts > Run workflow**, on `main`, with the version. The files are
in the run. The checks run there too, on what the run built:
- the firmware's, on both firmwares, the loader's and the tests on Ubuntu (job `checks`), each firmware's in five
  shards of about the same time, two checks at a time (four at a time ran each check half as fast on those runners);
- the page check (job `checks-pages`) and the program's (job `checks-program`) on Windows with its Microsoft Edge.

Each of these jobs keeps its passes between runs (GitHub's cache of the repository, `build/check-cache`), and a pass is
reused only when every input it read is the same, byte for byte, as when it held: the firmware or program of this run,
the check and the simulator, Python and Node. The memo of file hashes is not kept, so every input is hashed again. A
failure is never kept. Each job's `summary.json`, with its logs in the run, says which run and commit each reused pass
held in. The parts are kept for their commit and version only (they say their commit, and `finish` takes no others), so
a run after another of the same commit, such as the draft after a check run, does not build them again.
`check_mini_boot.py` needs M-VAVE's packages and runs here only. With **Attach the files to a draft release** they are also put into a draft, only when every check held, which
only those who may write to the repository see; a person looks at it and publishes it. A release
or a draft of the same version that is there already is not touched.

## The guide

The guide is a site of plain pages, made of the Markdown pages in [`docs/guide`](guide) by
[`tools/build_guide_site.py`](../tools/build_guide_site.py), with Python's standard library alone:

```
python -B tools/build_guide_site.py                  # docs/guide into build/guide-site; it starts at build/guide-site/index.html
python -B tools/build_guide_site.py --placeholders   # the pictures that are still to be made
python -B tools/build_guide_site.py --check build/guide-site
```

The same sources give the same bytes. After the pages are made, every link, anchor and picture is looked up, and an
address outside the site that is not the project's own on GitHub is refused: the build then fails and writes nothing.
The guide's pages link only to each other and to the project on GitHub; the other documents may link to the guide.

**One place for each thing.** How HyperRig is used is said in the guide and nowhere else: the README is a short way in,
[`INSTALLATION.md`](../INSTALLATION.md), [`MANUAL.md`](MANUAL.md) and [`MIDI_REFERENCE.md`](MIDI_REFERENCE.md) keep their
sections as one line each that leads to the guide's page, so that old links still arrive, and the change list links to
the guide's sources (`guide/page.md#section`). Inside the guide, a thing is described on one page and the others lead to
it; the record of what was tried on a pedal is on the page of the thing itself, and the page of the platforms lists
them. Tests hold the links from all of these, and that the MIDI reference's page agrees with the code.

**In a release.** `finish` adds `HyperRig-X.Y.Z-guide.zip`: that site with the list of its files (`guide-site.json`),
a word on how to open it and the notice. It reads nothing of the firmware, the program or the editor for it. The
archive is in `provenance.json` (`guide`: its edition, the number of its pages and files, the SHA-256 of its list)
and in `SHA256SUMS`, and the notes name it. `verify` holds that the archive is that site whole, with every file of
its list and no other, that its links still hold, and that it is this version's. A folder of an older release,
which has no guide, is verified as before.

**Which version it is for.** [`docs/guide/nav.json`](guide/nav.json) says it twice, for the navigation (`edition`) and for
the bar at the top of every page (`edition_short`): `For HyperRig 1.3.0, which is in development` while
`firmware/ultrarig/mini/product/VERSION` is a development version, and without `in development` for the release
itself. A test holds the two together, and `finish` refuses a guide that says another version, or that says of a
release that it is in development: when `VERSION` becomes the release's, the two lines of `nav.json` change with it.

**Its pictures** are of the editor with a simulated pedal, and every caption says so. They are made again from the
release's program and put into `docs/guide/images` after a look, with the record of what they were made from
(`pictures.json`); the installer's are those of the installer's check:

```
python -B tools/make_guide_pictures.py --bundle build/release-parts/editor --program build/program --installer build/CHECK-03 --output build/guide-pictures
```

**On the web.** The workflow [Publish the guide](../.github/workflows/guide.yml) builds the site with the same script and
puts it on GitHub Pages, at <https://danmigdev.github.io/hyperrig/>: when a release is published, from that release's
tag, and by hand. A pre-release does not replace the published guide. It uses GitHub's own actions for Pages and
nothing else; the job that builds may only read, and the job that publishes may write to Pages and nowhere else. It
was written and read as YAML, and its triggers, permissions and steps are held by a test; it was not run. Two things
are set on GitHub, once, by a person: **Settings > Pages > Source: GitHub Actions**, and in **Settings >
Environments > github-pages** the release tags (`v*`) among the branches and tags that may deploy, since that
environment lets only the default branch deploy at first. The three actions of Pages are pinned to the commits of
their releases, as the others are.

## The Android app of a release

The app is built from the editor archive of the same release and signed with the existing key, which is on one
computer and never in the workflow. So it is added to the draft the workflow made:

1. Download the draft's files into a fresh folder under `build/` and run `verify` on it.
2. Extract `HyperRig-X.Y.Z-editor.zip` and build the release app from its `editor/` folder, with the signing
   variables set as for 1.0.0 ([External release signing](../app/android/README.md#external-release-signing)):
   `python tools/build_android_editor.py --bundle PATH/editor --output build/android-release --release --tone3000-key FILE`.
   [`app/android/release.json`](../app/android/release.json) has the version, the `versionCode`, which rises with
   every app that is given out, and the editor's version, which is the release's.
3. `python -B tools/build_product_release.py android --output build/DRAFT --apk build/android-release/HyperRig-X.Y.Z-release.apk --check build/android-release/apk-check.json`
   checks that the app is of this version, was built from that folder's editor archive and is signed with the
   certificate whose SHA-256 is in `release/product.lock.json`; then it adds `HyperRig-X.Y.Z-Android.apk` and writes
   `provenance.json` and `SHA256SUMS` again.
4. Upload the app and the two files that changed to the draft, look at it, and publish.

Offline checks, emulator checks and a phone with a pedal are different things: record each as what it was.

## Android app-only 1.0.0

This is how the app-only release of 1.0.0 was made, for firmware 0.9.0. From 1.1.0 the app follows the section above.

The Android release is app version **1.0.0**, `versionCode` **1000001**, compatible with unchanged firmware **0.9.0**.
[`app/android/release.json`](../app/android/release.json) controls the app version independently of the firmware `VERSION`.
The app is a BLE editor only: no USB transport, firmware installation or Bluetooth music playback. **Level volumes** still requires
USB in the desktop editor. TONE3000 and Patchstorage are both implemented and required in the release APK.

### Inputs and build

Use the checked `editor/` from
[HyperRig-0.9.0-editor.zip](https://github.com/danmigdev/hyperrig/releases/download/v0.9.0/HyperRig-0.9.0-editor.zip),
verified against release v0.9.0 checksums. Keep that bundle and tested firmware unchanged; the Android builder derives a separate
web bundle and records its provenance. Python 3.12, Node.js 22+, JDK 21, Android SDK platform 36 and build-tools 36.0.0 are required.
Use the project-owned Gradle wrapper, not a global Gradle installation. All placeholders below are generic local paths or public
certificate fingerprints; run from the repository root, not an extracted download directory.

The [Android guide](../app/android/README.md#prepare-and-build-locally) documents asset-only preparation, debug builds, environment
setup and native/manual checks. The full CLI performs preparation, dependency installation, Gradle compilation and APK checks:

```text
python tools/build_android_editor.py --bundle PATH_TO_CHECKED_EDITOR --output build/android-debug --version-code 1000001 --tone3000-key PATH_TO_PUBLISHABLE_KEY
python tools/build_android_editor.py --bundle PATH_TO_CHECKED_EDITOR --output build/android-release --release --version-code 1000001 --tone3000-key PATH_TO_PUBLISHABLE_KEY
python tools/build_android_editor.py --bundle PATH_TO_CHECKED_EDITOR --check PATH_TO_RELEASE_APK --release --version-code 1000001 --tone3000-key PATH_TO_PUBLISHABLE_KEY --signer-sha256 EXPECTED_CERTIFICATE_SHA256
```

Each output directory must be new and below `build/`. Release output is `HyperRig-1.0.0-release.apk`; build/check does not install
or publish it. The release build requires the existing private keystore outside Git, the Android source and output trees, supplied
through `HYPERRIG_ANDROID_KEYSTORE`, `HYPERRIG_ANDROID_KEY_ALIAS`, `HYPERRIG_ANDROID_STORE_PASSWORD`,
`HYPERRIG_ANDROID_KEY_PASSWORD` and `HYPERRIG_ANDROID_SIGNER_SHA256`. See
[External release signing](../app/android/README.md#external-release-signing). Stable signing is required even for GitHub distribution
without an app store; keep the existing key private and securely backed up. Do not generate a replacement. Dependency installers and
Gradle do not receive the signing variables; the SDK signer signs the checked, aligned, non-debuggable APK separately.

The existing TONE3000 publishable key is intentionally embedded in the APK; only a `t3k_pub_...` key is accepted. Its input file stays
outside Git. Secret service keys, account tokens, signing keys and passwords belong in neither the APK nor Git. OAuth with PKCE keeps
account tokens in memory. Native `ServiceHttp`, not `CapacitorHttp`, bounds service responses before returning them to the editor.
The complete native runtime inventory and notices are
[`native-dependencies.json`](../app/android/native-dependencies.json) and
[`THIRD_PARTY_NOTICES.md`](../app/android/THIRD_PARTY_NOTICES.md); recheck them whenever dependencies change.

### Validation and publication gate

Run the [Android checks](../app/android/README.md#checks) with `HYPERRIG_ANDROID_TEST_BUNDLE` set to the checked bundle.
Record offline, emulator, live-service and real-phone results separately. Exercise reconnect/resume, authorization, interrupted
operations, native response limits and the acknowledged SAF export path (maximum 4 MiB); cancelled or failed backup exports must
not allow restore to continue. Test both connected services, including a complete account-login roundtrip where required.

Current validation: 76 Python tests passed with one recorded-hardware test skipped; 128 Node mobile cases passed. Live Patchstorage
returned HTTP 200; TONE3000's public authorization route reached sign-in. Account-login roundtrip and physical BLE/audio remain
unvalidated. Emulator QA is in progress, not passed. Neither offline checks nor emulator checks establish hardware or audio behavior.

After completed checks and release approval, stage these app-only assets:

| Asset | Contents |
| --- | --- |
| `HyperRig-1.0.0-Android.apk` | The verified release-signed APK, renamed without changing its bytes |
| `SHA256SUMS` | SHA-256 checksums for the final APK and provenance file |
| `provenance.json` | Source commit, app version/code, firmware compatibility, checked editor and derived-asset identity, APK hash, public signer fingerprint and test scope |

Retain the embedded `assets/public/android-build.json` and the builder's `apk-check.json` as build evidence. Public provenance must
not expose private paths, credentials, account data or device identifiers. An APK inspection pass is not device qualification.

The published release is GitHub tag `v1.0.0`, explicitly described as **Android app-only**, with the download
[HyperRig-1.0.0-Android.apk](https://github.com/danmigdev/hyperrig/releases/download/v1.0.0/HyperRig-1.0.0-Android.apk).
It is marked **Latest** on GitHub. That badge does not introduce firmware 1.0.0: the firmware, Windows program and checked editor remain
at v0.9.0. Do not use the normal `release.yml` product workflow as firmware 1.0.0, or replace/relabel the v0.9.0 assets.

Keep Windows and firmware download routes pinned to [v0.9.0](https://github.com/danmigdev/hyperrig/releases/tag/v0.9.0), and Android
routes pinned to `v1.0.0`. A global `latest` redirect selects the newest product release, not necessarily a firmware-bearing release.
Component download/update logic must inspect the available assets and their compatibility metadata rather than treating an app-only
release as a firmware update.
