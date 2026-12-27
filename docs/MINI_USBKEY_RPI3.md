# Pi 3 USB_KEY research record

This experiment belongs to the [read-only Pi 3 diagnostic](MINI_RPI_DIAGNOSTIC.md).
The Pi 4 audio service in HyperRig 1.5.0 is a separate project component.
Use the Windows installer and a verified pedal backup for supported recovery.

## Scope of the evidence

The original experiment models USB_KEY with two GPIO lines and a simulated
response from the boot ROM. Its reference was section 4.3 of the pinned
[m-bootloader specification](https://github.com/jvitkauskas/m-bootloader/blob/3ac7651a019fa44daba061b05654278496477b64/docs/SPEC.md#43-recovery-independent-of-a-valid-boot-image).
That example used a Pico and an SMK-37 Pro. Neither a Pi 3 nor a TANK-MINI
has been validated with this procedure.

The source and test are preserved at the revisions recorded in
`research/mini-usbkey-rpi3.json`. The report records host compilation
and simulated GPIO tests. Hardware compatibility, physical timing, USB-C
detection and enumeration, and recovery of a MINI all remain unverified.

## Reading the simulation

The default program uses simulated lines. The diagnostic only queries
metadata and does not request GPIO lines. Neither program needs a change
to the existing MIDI hub to run the offline tests.

- `ack_candidate` means a simulated response met the timing checks.
  It cannot establish the identity of a device or confirm recovery.
- The trace records monotonic timestamps, frame count, maximum delay
  and a bounded event list. The event count includes omitted events.
- A timeout or ambiguous result provides no recovery evidence. Keep
  unverified hardware procedures outside the installation workflow.
