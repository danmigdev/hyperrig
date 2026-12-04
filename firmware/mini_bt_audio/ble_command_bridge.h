/* PRIVATE bridge for reviewed application callers, never an L0204c744 alias. */
#ifndef HYPERRIG_BT_AUDIO_BLE_COMMAND_BRIDGE_H
#define HYPERRIG_BT_AUDIO_BLE_COMMAND_BRIDGE_H
#include "ble_app_owner.h"

/* Original caller ABI: six fixed arguments, NOT SDK varargs. On pi32v2 unsigned
 * and pointers are both 32 bits. The third argument carries a pointer for cmd9;
 * native tests must not truncate a host stack pointer into that legacy field.
 * Reviewed domains: editor other_space/other_send, MIDI room/send, advertising,
 * requested disconnect, and main-task connection/data-length requests.
 * Only the documented command/argc/value shapes are accepted. Unused trailing
 * register/stack arguments are ignored: assembly callers do not initialize them.
 * Cmd7/8 and every old-stack internal caller are deliberately unsupported.
 * Recompile ONLY ble_midi.c with L0204c744=hr_bt_app_legacy_command to derive its
 * new object. Other reviewed callsites require explicit later rebinding. Do not
 * define/alias L0204c744 globally: unreviewed host-internal callers share that name.
 * console_helpers_ble_drop also calls old L0204a5da separately; rebinding its
 * command5 alone is insufficient. Its callers need a new-owner drop operation.
 * Derived objects are ABI evidence, not automatically safe overlays: integration
 * must either retarget reviewed ORIGINAL callsites and retain their private
 * state, or consistently relink ALL product consumers to one derived instance.
 * Never graft a second MIDI/air private-state instance alongside fixed base
 * helpers/main-loop calls that still reach the original instance.
 */
int hr_bt_app_legacy_command(unsigned command, unsigned argc, unsigned a,
                             const void *b, unsigned c, unsigned d);
#endif
