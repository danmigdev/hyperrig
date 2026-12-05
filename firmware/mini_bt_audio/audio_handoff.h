/* The hand-over of decoded PCM from the decoder (a task of the second core) to the IIS IRQ of the first, which the
 * btstack task of the first core controls. No decoder or driver-buffer ownership here. */
#ifndef HYPERRIG_AUDIO_HANDOFF_H
#define HYPERRIG_AUDIO_HANDOFF_H
#include "pcm.h"

#define HR_AUDIO_HANDOFF_FRAMES HR_BT_PCM_STORAGE_FRAMES
#define HR_AUDIO_IRQ_PUSH_FRAMES 128u

enum {
    HR_AUDIO_OK = 0, HR_AUDIO_EMPTY = 1, HR_AUDIO_FULL = 2,
    HR_AUDIO_INVALID = -1, HR_AUDIO_OWNER = -2, HR_AUDIO_STALE = -3,
    HR_AUDIO_BUSY = -4, HR_AUDIO_EXHAUSTED = -5, HR_AUDIO_TIMER = -6,
    HR_AUDIO_CONTRACT = -7
};

/* Zero-initialized, disjoint, persistent caller storage; never move/reinitialize.
 * The decoder fills unpublished slots, then publishes them under the cross-core lock that the control takes too
 * (hr_bt_resident_irq_system_disable), and only into the epoch they were decoded for.
 * PCM metadata and applied_epoch belong to the IIS consumer. The task only writes unpublished samples. */
struct hr_audio_handoff {
    uint32_t tag, epoch, enabled, source_hz, gain, target_ms;
    uint32_t written, read, applied_epoch, initialized, fault;
    uint32_t write_slot, epoch_slot;
    /* pcm.ring[] is shared by the decoder on the second core and the IRQ on the first.
     * written publishes producer frames. pcm.written is the IRQ's playback
     * watermark, advanced at the old rate. read releases consumed frames. */
    struct hr_bt_pcm pcm;
};

/* Init, control and gain reject all but the existing CPU0 btstack task with interrupts enabled; room and publish
 * reject all but a task of the second core. No cross-task queue identifiers or alternate scheduler are introduced. */
int hr_audio_task_context(void);
int hr_audio_irq_context(void);
/* The second core, in a task: where the decoder runs (room and publish). */
int hr_audio_decoder_context(void);
int hr_audio_handoff_init(struct hr_audio_handoff *h, unsigned target_ms);
int hr_audio_handoff_control(struct hr_audio_handoff *h, unsigned enabled, unsigned hz);
int hr_audio_handoff_gain(struct hr_audio_handoff *h, unsigned gain);
int hr_audio_handoff_room(struct hr_audio_handoff *h, uint32_t epoch, unsigned frames);
int hr_audio_handoff_publish(struct hr_audio_handoff *h, uint32_t epoch,
    const int16_t *stereo, unsigned frames);
/* Called synchronously only by the verified IIS output wrapper, CPU0 IRQ11.
 * At most 128 source frames pushed and exactly 64 stereo frames mixed. */
int hr_audio_handoff_render(struct hr_audio_handoff *h, void *half, unsigned bytes);
#endif
