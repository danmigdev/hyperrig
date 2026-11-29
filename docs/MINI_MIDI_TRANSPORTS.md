# MIDI from a controller on the pedal's port, and over Bluetooth

MIDI reaches the pedal over the USB cable from a computer or a USB MIDI host ([MANUAL](MANUAL.md#midi)). In 0.8.0 it comes over
Bluetooth as well, the pedal being a Bluetooth MIDI device that an app or a wireless controller connects to
([MANUAL](MANUAL.md#midi-over-bluetooth)). Still to come: a controller (an M-VAVE Chocolate, a MIDI Captain, a keyboard) plugged
straight into the pedal's USB port. Whatever comes in by them is done as the cable's is, by the same code, so the MIDI map of 0.7.0
acts on them without a change.

## What there is

| Part | File | Checked |
|---|---|---|
| The way in: events of USB-MIDI 1.0 into the row the cable's go into, done in the main task as theirs, also when the cable's MIDI port is off | `midi_usb.h` (`hyperrig_midi_events`), `midi.c` | `tools/check_mini_transports.py`, `tools/check_mini_midi.py` |
| The USB host's MIDI class: the MIDI streaming interface found in a configuration, the steps of finding a controller (a reset, its device descriptor, an address, its configuration, chosen), its packets read in each turn and given on, a full row, a controller taken out and put back, a device that is no MIDI controller | `usb_host_midi.c` | `tools/check_mini_transports.py`, with a simulated controller |
| MIDI over Bluetooth Low Energy: packets of the standard service, their times left out, running status, real time, SysEx over two packets, into the way in | `ble_midi.c` | `tools/check_mini_transports.py` |
| The MIDI service in the pedal's table of attributes: the application's fifteen attributes byte for byte (the editor's handles stay), then the service at 16, its characteristic at 17 and 18, its subscription at 19, both read and written only on an encrypted link; the two callbacks of the table, which give every other handle to the application's | `ble_midi.c` (`hyperrig_att_table`, `hyperrig_att_read`, `hyperrig_att_write`), `flash/020543a6_system.s` | `tools/check_mini_transports.py` |
| MIDI in and out only for a link the pedal takes changes from (paired, or that showed the key); out as notifications with a head and times, in pieces of the link's MTU; the whole state when a link subscribes | `ble_midi.c`, `midi.c` | `tools/check_mini_transports.py` |
| The advertisement: the MIDI service's UUID in place of the editor's; the editor finds the pedal by its name | `flash/0200f8ec_console_helpers.s`, `tools/build_mini_dev_editor.py` | `tools/check_mini_transports.py` |
| A controller's session, against the firmware's code: discovery of the table as a client makes it, a page at a time (the MIDI service, its characteristic read, written without response and notified, its subscription; the editor's handles where they were), the advertisement's structures, random streams both ways in the forms controllers write (running status with and without a time, real time inside a message and inside SysEx, SysEx over several packets, ATT_MTU 23 to 517) read strictly, and a session through `midi.c`: not let in, let in and the whole state, program changes and scenes told back, an echo, unsubscribed, the link lost and another | `ble_midi.c`, `midi.c` | `tools/check_mini_ble_central.py`, with a simulated controller written from the specifications |
| A controller that pairs at every connection and does not bond: remembered by its address when it subscribes on a link the pedal takes changes from (the four newest, section C of HyperRig's record, written by the pedal), let pair again outside the minute; that link takes and sends MIDI and no changes, until it shows the key. A link that has subscribed to MIDI is kept by the application's rule for links without the key and by `air.c`'s silence. Forget phones and computers forgets the controllers | `ble_midi.c`, `own.c`, `air.c`; product options in `boundary_hooks_sm_handler`, `console_helpers_key_window`, the main task's rule, `bond_records_and_prints_bond_reset` | `tools/check_mini_ble_controllers.py`, `tools/check_mini_own.py` |

They follow the USB 2.0 specification (chapter 9), the USB Device Class Definition for MIDI Devices 1.0 and the Specification for
MIDI over Bluetooth Low Energy 1.0. The USB host's parts are not reached on the pedal yet: what is below them is open. MIDI over
Bluetooth is complete as a peripheral; a first trial on a pedal is below.

## What is open

**The port as host.** The application has the device side of JieLi's USB driver and its detection of a computer, not the host side.
The AC79 SDK has a host stack in source (`apps/common/usb/host`: `usb_host.c`, `usb_ctrl_transfer.c`, `usb_bulk_transfer.c`) over
functions of the controller in host mode (`usb_h_sie_init`, `usb_h_chirp_and_reset`, `usb_h_ep_config`, `usb_h_ep_read_async` and
others, declared in `include_lib/driver/cpu/wl82/asm/usb.h`), which are in the SDK's library `cpu.a`, not in source. So either
those functions of the library are linked into the image (a new pinned input of the build, Apache License 2.0; they come with a
second copy of the device functions that the application has, with state of their own), or the host side of the controller is
written from documentation, of which there is none public beyond that header. `usb_host_port.c` is where it goes: the reset of the
bus, a control transfer and a read of a bulk endpoint. Until it is written they answer that there is no host, and nothing starts
the host.

**Power for the controller.** A controller without a battery takes 5 V from the host. Whether the TANK-MINI's USB-C port can give
it (a source role, as with an OTG adapter) depends on its board, which is not known here.

**When to be host.** Host only when no computer is there and the setting is on, off by default; with a computer the port is the
device it always was, as the editor and the updates need. The application's detection of a computer tells which.

**Long packets.** What one packet brings goes into the row of the cable's MIDI, 128 bytes of MIDI; the rest of a longer packet is lost, since Bluetooth cannot make the other device wait. That is 42 messages each with its own time, which only a computer's app sending a burst over a link with a large MTU comes near; a controller sends one or two at a time.

**Clients that kept the table.** A computer or phone that was paired with an older HyperRig may have kept the table of then
(handles 1 to 15) and not look for the MIDI service; forgetting the pedal there and pairing again makes it read the table anew.

**The pedal as central.** A Chocolate Plus (a FootCtrlPlus) is a central: it connects to the pedal (trial of 29 Nov), so the pedal
need not be one for it. For a controller that is only a peripheral, the pedal would have to scan for it, connect and find
its MIDI characteristic. The SDK has the central role in its examples (`apps/common/ble/le_net_central.c`, `apps/common/ble/multi_demo`);
whether the application's Bluetooth library has the parts of it, and whether the radio can be central while the editor's link is up,
are to be found on the pedal.

## Trials for the pedal (by its owner)

With a trial program of 0.8.0, which its owner installs.

1. **A wireless controller.** Bluetooth on at the pedal (A and B held three seconds); within the minute, the controller looks for a
   Bluetooth MIDI device and connects to HyperRig. Does it pair? Then: a preset and a scene from the controller; a preset changed on the
   pedal, and the controller's lights. The pedal off and on again, Bluetooth on: does the controller connect by itself?
2. **A computer's MIDI app.** On Windows, pair HyperRig in the Bluetooth settings within the minute; a MIDI app (a monitor) opens it as
   a MIDI port: what the pedal sends when a preset changes, and a program change sent to it.
3. **The editor.** The program still finds the pedal over Bluetooth, and edits it, with a controller connected and without.
4. **Power from the port.** A controller that takes its power from USB, on an OTG adapter in the pedal's USB-C port: does it light up?
   (For the pedal as USB host, which is not done.)

**What a trial found (29 Nov 2026, trial programs of 0.8.0).** A FootCtrlPlus connected to the pedal as a central, paired in the
minute, subscribed, got the whole state, and its switches sent program changes that changed the preset (the editor followed). It asks
to pair at every connection and does not bond, so outside the minute it was refused, again and again, each refusal a short gap in the
sound; and the pedal ended its link a minute after it paired (the application's rule for a link without the key). Both are what the
controllers that pair each time are for (above). With them (a trial program of 0.8.0, the same day) the FootCtrlPlus paired once in
the minute, stayed connected, and came back by itself after it and the pedal were switched off and on.
