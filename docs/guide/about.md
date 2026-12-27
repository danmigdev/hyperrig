# Licence, privacy and support

HyperRig runs on the M-VAVE TANK-MINI and Raspberry Pi 4 with Pisound. It is independently maintained and based on UltraRig. Its home is [github.com/danmigdev/hyperrig](https://github.com/danmigdev/hyperrig).

## Licence

**Noncommercial use only.** HyperRig is under the PolyForm Noncommercial License 1.0.0, as UltraRig is, on which it is based; the parts of others keep their own licences.

- [The licence](https://github.com/danmigdev/hyperrig/blob/main/LICENSE.md).
- [The notice](https://github.com/danmigdev/hyperrig/blob/main/release/NOTICE.md) says what is in it and whose it is.

The program's folder `licenses` has the licence, the notice and the licences of the parts of others.

HyperRig is not affiliated with M-VAVE, with UltraRig's author or with TONE3000. Browsing tones in the editor is powered by TONE3000.

## No warranty

Installing HyperRig replaces the firmware of the pedal, at your own risk and without any warranty. What was tried, and what was not, is in [platforms and what was tried](platforms.md).

## Privacy

No telemetry, no donations, no automatic reports.

- The editors use the local network to discover and control a [Raspberry Pi](raspberry-pi.md). Use a trusted network. By default, other devices on that network can connect to the Pi, and editor traffic is unencrypted.
- **Browse TONE3000** and **Browse Patchstorage** contact their respective online services.
- Reporting an issue opens GitHub, where you look at it and send it yourself.
- This guide is plain pages: they load nothing from elsewhere, set no cookies and have no counter in them. Its search runs in your browser. From 1.3.0 on, each release has the guide as `HyperRig-<version>-guide.zip`, to be read without a network.

## Support

Bugs and wishes go to the [issue tracker](https://github.com/danmigdev/hyperrig/issues), in English. In the editor, **Report an issue on GitHub** opens the form; nothing is sent by itself.

Say what happened and what you expected, the steps, the pedal, how it is connected, your Windows, and the version of HyperRig. **Copy diagnostics** in the editor and the files in `%APPDATA%\HyperRig\logs` help: look at them first and send only the part that matters.

Do not attach the copy of a pedal (`%APPDATA%\HyperRig\pedals`), presets you want to keep to yourself, or captures and IRs of others. The copies hold what is only yours and your pedal's.

There are no donations and no paid support.

## Removing the program

Nothing is installed on the computer: to remove the program, delete its folder. Delete `%APPDATA%\HyperRig` only when you do not need the copies of your pedal any more: they are the way back to the original firmware.

## For developers

How a release is built, the firmware's sources and where everything comes from are in the repository: start from its [README](https://github.com/danmigdev/hyperrig#for-developers).
