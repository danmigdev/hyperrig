#include "audio_handoff.h"
#include "resident_irq.h"
#include "resident_os.h"
#include <string.h>

_Static_assert(HR_AUDIO_HANDOFF_FRAMES >= HR_BT_PCM_CAPACITY + HR_BT_PCM_BLOCK_MAX, "producer headroom");
#define HANDOFF_TAG UINT32_C(0x48414831)

#ifdef HYPERRIG_AUDIO_NATIVE_TEST
extern unsigned hr_audio_test_core(void);
#define core_id() hr_audio_test_core()
#else
static unsigned core_id(void)
{
    unsigned n;
    __asm__ volatile("%0 = cnum" : "=r"(n) :: "memory");
    return n;
}
#endif

int hr_audio_task_context(void)
{
    const char *name;
    if (core_id() || hr_bt_resident_irq_in_context_bool() || hr_bt_resident_irq_disabled())
        return 0;
    name = hr_bt_resident_os_current_task_name();
    return name && (!strcmp(name, "btstack") || !strcmp(name, "#C0btstack"));
}

int hr_audio_irq_context(void)
{
    return !core_id() && hr_bt_resident_irq_in_context_bool();
}

int hr_audio_decoder_context(void)
{
    return core_id() == 1 && !hr_bt_resident_irq_in_context_bool();
}

static int valid(const struct hr_audio_handoff *h)
{
    return h && h->tag == HANDOFF_TAG && h->written - h->read <= HR_AUDIO_HANDOFF_FRAMES;
}

int hr_audio_handoff_init(struct hr_audio_handoff *h, unsigned target_ms)
{
    if (!hr_audio_task_context()) return HR_AUDIO_OWNER;
    if (!h || h->tag || target_ms < HR_BT_PCM_TARGET_MIN_MS || target_ms > HR_BT_PCM_TARGET_MAX_MS)
        return HR_AUDIO_INVALID;
    /* Do not touch pcm: first IRQ initializes its metadata without clearing RAM. */
    h->epoch = 1;
    h->write_slot = h->epoch_slot = 0;
    h->enabled = h->written = h->read = h->applied_epoch = h->initialized = h->fault = 0;
    h->source_hz = 48000;
    h->target_ms = target_ms;
    h->gain = HR_BT_PCM_GAIN_ONE;
    h->tag = HANDOFF_TAG;
    return HR_AUDIO_OK;
}

int hr_audio_handoff_control(struct hr_audio_handoff *h, unsigned enabled, unsigned hz)
{
    if (!hr_audio_task_context()) return HR_AUDIO_OWNER;
    if (!valid(h) || enabled > 1 || (hz != 16000 && hz != 32000 && hz != 44100 && hz != 48000))
        return HR_AUDIO_INVALID;
    if (h->epoch == UINT32_MAX) return HR_AUDIO_EXHAUSTED;
    /* Interrupts off for the consumer on this core, and the cross-core lock for the producer on the other. */
    hr_bt_resident_irq_system_disable();
    ++h->epoch;
    h->enabled = enabled;
    h->source_hz = hz;
    h->read = h->written;
    h->epoch_slot = h->write_slot;
    hr_bt_resident_irq_system_enable();
    return HR_AUDIO_OK;
}

int hr_audio_handoff_gain(struct hr_audio_handoff *h, unsigned gain)
{
    if (!hr_audio_task_context()) return HR_AUDIO_OWNER;
    if (!valid(h) || gain > HR_BT_PCM_GAIN_ONE) return HR_AUDIO_INVALID;
    hr_bt_resident_irq_local_disable();
    h->gain = gain;
    hr_bt_resident_irq_local_enable();
    return HR_AUDIO_OK;
}

int hr_audio_handoff_room(struct hr_audio_handoff *h, uint32_t epoch, unsigned frames)
{
    uint32_t read;
    if (!hr_audio_decoder_context()) return HR_AUDIO_OWNER;
    if (!h || h->tag != HANDOFF_TAG || !frames || frames > HR_BT_PCM_BLOCK_MAX) return HR_AUDIO_INVALID;
    /* A look from the other core: `read` only grows towards `written`, so an old value says less room, never more;
     * the epoch is checked again where the frames are committed. */
    read = h->read;
    return epoch != h->epoch || !h->enabled ? HR_AUDIO_STALE :
        frames > HR_AUDIO_HANDOFF_FRAMES - (h->written - read) ? HR_AUDIO_FULL : HR_AUDIO_OK;
}

int hr_audio_handoff_publish(struct hr_audio_handoff *h, uint32_t epoch,
    const int16_t *stereo, unsigned frames)
{
    unsigned i;
    int result = hr_audio_handoff_room(h, epoch, frames);
    uintptr_t x = (uintptr_t)h, y = (uintptr_t)stereo;
    if (result) return result;
    if (!stereo || (x <= y ? y - x < sizeof *h : x - y < frames * 4u)) return HR_AUDIO_INVALID;
    /* The only writer owns the unpublished suffix. The IRQ reads no slot
     * beyond the previously published cursor, whatever this copy does meanwhile. */
    unsigned at = h->write_slot;
    for (i = 0; i < frames; ++i) {
        h->pcm.ring[at][0] = stereo[2 * i];
        h->pcm.ring[at][1] = stereo[2 * i + 1];
        at = hr_pcm_advance_slot(at, 1);
    }
    /* Committed under the lock the control takes on the other core, and only into the epoch they were decoded for. */
    hr_bt_resident_irq_system_disable();
    if (epoch != h->epoch || !h->enabled) {
        result = HR_AUDIO_STALE;
    } else {
        h->write_slot = at;
        h->written += frames;
    }
    hr_bt_resident_irq_system_enable();
    return result;
}

#ifdef HYPERRIG_PROBE                             /* a trial build that measures: see audio_owner.c */
extern uint32_t hr_audio_probe_time[8];
extern uint32_t hr_audio_probe_pcm[4];          /* the mixer's underruns, starts, frames queued and refusals, at the last half block */
extern uint32_t hr_audio_probe_more[5];         /* [0] the fewest frames queued while it played, and 1; [1] half blocks with a stream on and nothing played */
static inline __attribute__((always_inline)) int render(struct hr_audio_handoff *h, void *half, unsigned bytes);
int hr_audio_handoff_render(struct hr_audio_handoff *h, void *half, unsigned bytes)
{
    uint32_t from = *(volatile uint32_t *)0x10704u, took, *t = hr_audio_probe_time + 4;
    int result = render(h, half, bytes);
    took = *(volatile uint32_t *)0x10704u - from;
    ++t[0];
    t[1] += took;
    if (!t[2] || took < t[2]) t[2] = took;
    if (took > t[3]) t[3] = took;
    return result;
}
#define hr_audio_handoff_render render
static inline __attribute__((always_inline))
#endif
int hr_audio_handoff_render(struct hr_audio_handoff *h, void *half, unsigned bytes)
{
    struct hr_bt_pcm_status status;
    unsigned n;
    int result;
    uintptr_t x = (uintptr_t)h, y = (uintptr_t)half;
    if (!hr_audio_irq_context()) return HR_AUDIO_OWNER;
    if (!valid(h) || !half || (y & 3) || bytes != 512 || y > UINTPTR_MAX - bytes ||
        (x <= y ? y - x < sizeof *h : x - y < bytes)) return HR_AUDIO_INVALID;
    if (!h->initialized) {
        if (hr_bt_pcm_init(&h->pcm, h->source_hz, h->target_ms)) return HR_AUDIO_INVALID;
        h->initialized = 1;
    }
    if (h->applied_epoch != h->epoch) {
        if (h->enabled) (void)hr_bt_pcm_start(&h->pcm, h->source_hz);
        else (void)hr_bt_pcm_stop(&h->pcm);
        /* control() advanced read past all old-epoch frames. Frames published
         * before this first IRQ are already in the new epoch, in ring order. */
        h->pcm.read = h->pcm.written = h->read;
        h->pcm.read_slot = h->pcm.write_slot = h->epoch_slot;
        h->applied_epoch = h->epoch;
    }
    (void)hr_bt_pcm_set_gain(&h->pcm, h->gain);
    if (hr_bt_pcm_get_status(&h->pcm, &status)) return HR_AUDIO_INVALID;
#ifdef HYPERRIG_PROBE
    hr_audio_probe_pcm[0] = status.underruns;
    hr_audio_probe_pcm[1] = status.starts;
    hr_audio_probe_pcm[2] = status.queued_frames;
    hr_audio_probe_pcm[3] = status.backpressure;
    if (h->enabled && !status.playing)
        ++hr_audio_probe_more[1];
    else if (h->enabled && (!hr_audio_probe_more[0] || status.queued_frames + 1u < hr_audio_probe_more[0]))
        hr_audio_probe_more[0] = status.queued_frames + 1u;
#endif
    n = h->enabled ? h->written - h->pcm.written : 0;
    if (n > HR_AUDIO_IRQ_PUSH_FRAMES) n = HR_AUDIO_IRQ_PUSH_FRAMES;
    if (n > HR_BT_PCM_CAPACITY - status.queued_frames) n = HR_BT_PCM_CAPACITY - status.queued_frames;
    h->pcm.written += n;
    h->pcm.write_slot = hr_pcm_advance_slot(h->pcm.write_slot, n);
    result = hr_bt_pcm_mix_packed(&h->pcm, half, bytes);
    if (result == HR_BT_PCM_OK)
        h->read = h->pcm.read;
    return result;
}
