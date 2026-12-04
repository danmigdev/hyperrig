#ifndef HYPERRIG_AUDIO_OUTPUT_HOOK_H
#define HYPERRIG_AUDIO_OUTPUT_HOOK_H
#include "audio_handoff.h"

typedef void (*hr_audio_output_fn)(void *, unsigned char *, int, unsigned char);
/* Slot identities MUST come from a separately verified current-ELF/startup
 * integration, not the specialized old setter (which ignores its arguments).
 * No numeric addresses are embedded. Input callback slots are never supplied. */
struct hr_audio_output_binding {
    void * volatile *context_slot;
    hr_audio_output_fn volatile *callback_slot;
    void *expected_context;
    hr_audio_output_fn expected_callback;
};
struct hr_audio_output_hook {
    struct hr_audio_output_binding binding;
    struct hr_audio_handoff *handoff;
    unsigned tag, installed, in_callback, faults, calls;
};
/* Persistent zero-initialized/disjoint storage. Install once only, on btstack.
 * Unexpected current ownership, reinitialization and unpaired slots fail closed.
 * Hardware setup/close must be serialized with detach; caller verifies physical
 * slot/IRQ11 identity and driver lifetime before supplying this binding. */
int hr_audio_output_hook_install(struct hr_audio_output_hook *hook,
    struct hr_audio_handoff *handoff, const struct hr_audio_output_binding *binding);
int hr_audio_output_hook_check(struct hr_audio_output_hook *hook);
/* Restore a still-owned hook after the driver registered its exact original
 * callback/context pair again. Unexpected or partial pairs are rejected. */
int hr_audio_output_hook_restore(struct hr_audio_output_hook *hook);
int hr_audio_output_hook_detach(struct hr_audio_output_hook *hook);
void hr_audio_output_hook_callback(void *context, unsigned char *half, int bytes, unsigned char lane);
#endif
