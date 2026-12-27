# Install HyperRig 1.5.0

Use a Windows 10 or 11 x64 computer. From [Releases](https://github.com/danmigdev/hyperrig/releases),
choose the matching `HyperRig-<version>-Windows-x64.zip`, extract the entire folder
and start `HyperRig.exe`. The same program installs both rigs.

## TANK-MINI

Use the original **011** firmware and a USB data cable. If necessary, update the original firmware
with M-Upgrade first. Installing HyperRig replaces the pedal firmware. Keep the full backup that
the installer makes. TANK-G and TANK-B require different firmware.

[First run with pictures](https://danmigdev.github.io/hyperrig/first-run.html) ·
[Restore the original firmware](docs/guide/recovery.md)

## Raspberry Pi 4 with Pisound

Prepare Raspberry Pi OS Lite 64-bit with SSH and put the Pi and computer on the same network.
Choose **Install HyperRig on a Raspberry Pi**. Follow the [Pi setup guide](docs/guide/raspberry-pi.md)
for audio levels, routing and linked presets.

## Update

- **Pedal** — Connect over USB and choose **Update now**. [Your presets stay in place](docs/guide/updating.md).
- **Pi** — Save live edits first. Run the Pi installer again from the newer Windows program.
- **Android** — Install the [matching editor](docs/guide/android.md) after updating the device.

[Troubleshooting](docs/guide/troubleshooting.md) · [Support](SUPPORT.md)
