#include "audio_output_hook.h"
#include "resident_irq.h"

#define HOOK_TAG 0x4841484bu
static int overlap(const void *a, unsigned an, const void *b, unsigned bn)
{
    uintptr_t x = (uintptr_t)a, y = (uintptr_t)b;
    return x <= y ? y - x < an : x - y < bn;
}
static int paired(const struct hr_audio_output_hook *h)
{
    return *h->binding.context_slot == h &&
        *h->binding.callback_slot == hr_audio_output_hook_callback;
}
int hr_audio_output_hook_install(struct hr_audio_output_hook *h,
    struct hr_audio_handoff *handoff, const struct hr_audio_output_binding *b)
{
    int result = HR_AUDIO_OK;
    if (!hr_audio_task_context()) return HR_AUDIO_OWNER;
    if (!h || !handoff || !b || h->tag || !handoff->tag || !b->context_slot || !b->callback_slot ||
        !b->expected_callback || b->expected_callback == hr_audio_output_hook_callback ||
        ((uintptr_t)b->context_slot % sizeof(void *)) ||
        ((uintptr_t)b->callback_slot % sizeof(hr_audio_output_fn)) ||
        overlap(h, sizeof *h, handoff, sizeof *handoff) || overlap(h, sizeof *h, b, sizeof *b) ||
        overlap(b, sizeof *b, handoff, sizeof *handoff) ||
        overlap(b, sizeof *b, (const void *)b->context_slot, sizeof(void *)) ||
        overlap(b, sizeof *b, (const void *)b->callback_slot, sizeof(hr_audio_output_fn)) ||
        overlap(h, sizeof *h, (const void *)b->context_slot, sizeof(void *)) ||
        overlap(h, sizeof *h, (const void *)b->callback_slot, sizeof(hr_audio_output_fn)) ||
        overlap(handoff, sizeof *handoff, (const void *)b->context_slot, sizeof(void *)) ||
        overlap(handoff, sizeof *handoff, (const void *)b->callback_slot, sizeof(hr_audio_output_fn)) ||
        overlap((const void *)b->context_slot, sizeof(void *), (const void *)b->callback_slot, sizeof(hr_audio_output_fn)))
        return HR_AUDIO_INVALID;
    hr_bt_resident_irq_local_disable();
    if (*b->context_slot != b->expected_context || *b->callback_slot != b->expected_callback)
        result = HR_AUDIO_CONTRACT;
    else {
        h->binding = *b;
        h->handoff = handoff;
        h->installed = 1;
        h->in_callback = h->faults = h->calls = 0;
        h->tag = HOOK_TAG;
        *b->context_slot = h;
        *b->callback_slot = hr_audio_output_hook_callback;
    }
    hr_bt_resident_irq_local_enable();
    return result;
}
int hr_audio_output_hook_check(struct hr_audio_output_hook *h)
{
    int result;
    if (!hr_audio_task_context()) return HR_AUDIO_OWNER;
    if (!h || h->tag != HOOK_TAG || !h->installed) return HR_AUDIO_INVALID;
    hr_bt_resident_irq_local_disable();
    result = paired(h) ? HR_AUDIO_OK : HR_AUDIO_CONTRACT;
    hr_bt_resident_irq_local_enable();
    return result;
}
int hr_audio_output_hook_restore(struct hr_audio_output_hook *h)
{
    int result = HR_AUDIO_OK;
    if (!hr_audio_task_context()) return HR_AUDIO_OWNER;
    if (!h || h->tag != HOOK_TAG || !h->installed) return HR_AUDIO_INVALID;
    hr_bt_resident_irq_local_disable();
    if (!paired(h)) {
        if (*h->binding.context_slot != h->binding.expected_context ||
            *h->binding.callback_slot != h->binding.expected_callback)
            result = HR_AUDIO_CONTRACT;
        else {
            *h->binding.context_slot = h;
            *h->binding.callback_slot = hr_audio_output_hook_callback;
#ifdef HYPERRIG_PROBE                             /* a trial build that measures (firmware/ultrarig/mini/product/probe.c, PROBE MUSIC) */
            {
                extern uint32_t hr_audio_probe_more[5];     /* [3] how often the application's own callback was back and the hook was put in again */
                ++hr_audio_probe_more[3];
            }
#endif
        }
    }
    hr_bt_resident_irq_local_enable();
    return result;
}
int hr_audio_output_hook_detach(struct hr_audio_output_hook *h)
{
    int result = hr_audio_output_hook_check(h);
    if (result) return result;
    if (h->handoff->enabled) return HR_AUDIO_BUSY;
    hr_bt_resident_irq_local_disable();
    if (!paired(h)) result = HR_AUDIO_CONTRACT;
    else {
        *h->binding.context_slot = h->binding.expected_context;
        *h->binding.callback_slot = h->binding.expected_callback;
        h->installed = 0;
    }
    hr_bt_resident_irq_local_enable();
    return result;
}
void hr_audio_output_hook_callback(void *context, unsigned char *half, int bytes, unsigned char lane)
{
    struct hr_audio_output_hook *h = context;
    /* Installed context has program lifetime. Never save or free the DMA half. */
    if (!h || h->tag != HOOK_TAG) return;
    unsigned nested = h->in_callback;
    h->in_callback = 1;
    h->binding.expected_callback(h->binding.expected_context, half, bytes, lane);
    ++h->calls;
    if (!hr_audio_irq_context() || !h->installed || nested || !paired(h) || lane || bytes != 512)
        ++h->faults;
    else if (hr_audio_handoff_render(h->handoff, half, (unsigned)bytes))
        ++h->faults;
    h->in_callback = nested;
}
