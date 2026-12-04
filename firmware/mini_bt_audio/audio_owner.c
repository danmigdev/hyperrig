#include "audio_owner.h"
#include "resident_irq.h"
#include "resident_timer.h"
#include <string.h>

#define OWNER_TAG UINT32_C(0x48414f31)
/* SDK signature verified from raw a2dp_media_codec.c.o, not an OS alias. */
extern void a2dp_media_free_packet(uint8_t *packet);
/* One pointer only. A timer carries an immutable integer generation, not a
 * pointer to a cookie that a subsequent start could overwrite while queued. */
static struct hr_audio_owner *registered_owner;
static int (*output_ready)(void);

static int enter(struct hr_audio_owner *o)
{
    if (!hr_audio_task_context()) return HR_AUDIO_OWNER;
    if (!o || o != registered_owner || o->tag != OWNER_TAG) return HR_AUDIO_INVALID;
    if (o->busy) return HR_AUDIO_BUSY;
    o->busy = 1;
    return HR_AUDIO_OK;
}
static int leave(struct hr_audio_owner *o, int result)
{
    o->last_error = result;
    o->busy = 0;
    return result;
}
static void timer_work(void *token)
{
    if (registered_owner)
        (void)hr_audio_owner_work(registered_owner, (uint32_t)(uintptr_t)token);
}

int hr_audio_owner_init(struct hr_audio_owner *o, struct hr_audio_handoff *h, unsigned target_ms)
{
    uintptr_t x = (uintptr_t)o, y = (uintptr_t)h;
    int result;
    if (!hr_audio_task_context()) return HR_AUDIO_OWNER;
    if (!o || !h || o->tag || registered_owner ||
        (x <= y ? y - x < sizeof *o : x - y < sizeof *h)) return HR_AUDIO_INVALID;
    result = hr_audio_handoff_init(h, target_ms);
    if (result) return result;
    if (hr_sbc_init(&o->decoder)) return HR_AUDIO_INVALID;
    o->tag = OWNER_TAG;
    o->handoff = h;
    o->generation = 1;
    o->running = o->busy = o->timer = 0;
    o->packets = o->released = o->oversize = o->decoded = o->samples = 0;
    o->backpressure = o->stale = 0;
    o->last_error = 0;
    registered_owner = o;
    return HR_AUDIO_OK;
}

int hr_audio_owner_set_output_guard(struct hr_audio_owner *o, int (*ready)(void))
{
    int result = enter(o);
    if (result) return result;
    if (o->running) return leave(o, HR_AUDIO_BUSY);
    output_ready = ready;
    return leave(o, HR_AUDIO_OK);
}

int hr_audio_owner_start(struct hr_audio_owner *o, const uint8_t codec[4])
{
    int result = enter(o);
    if (result) return result;
    if (o->running) return leave(o, HR_AUDIO_BUSY);
    /* Reserve a generation for failure/stop; never wrap a timer token. */
    if (o->generation >= UINT32_MAX - 1 || o->handoff->epoch >= UINT32_MAX - 1)
        return leave(o, HR_AUDIO_EXHAUSTED);
    if (hr_bt_media_init(&o->media, codec)) return leave(o, HR_AUDIO_INVALID);
    hr_sbc_discontinuity(&o->decoder);
    result = hr_audio_handoff_control(o->handoff, 1, o->media.source_hz);
    if (result) return leave(o, result);
    ++o->generation;
    o->running = 1;
    o->timer = hr_bt_resident_sys_timer_add((void *)(uintptr_t)o->generation, timer_work,
        HR_AUDIO_TIMER_MS);
    if (!o->timer) {
        o->running = 0;
        ++o->generation;
        (void)hr_audio_handoff_control(o->handoff, 0, o->media.source_hz);
        return leave(o, HR_AUDIO_TIMER);
    }
    return leave(o, HR_AUDIO_OK);
}

int hr_audio_owner_stop(struct hr_audio_owner *o)
{
    uint16_t timer;
    int result = enter(o);
    if (result) return result;
    if (!o->running) return leave(o, HR_AUDIO_OK);
    result = hr_audio_handoff_control(o->handoff, 0, o->media.source_hz);
    if (result) return leave(o, result);
    o->running = 0;
    ++o->generation;
    timer = o->timer;
    o->timer = 0;
    /* Invalidate work and publication BEFORE deletion, which can wait for a
     * timer-task post. Never call deletion with local interrupts disabled. */
    hr_bt_resident_sys_timer_del(timer);
    (void)hr_bt_media_discontinuity(&o->media);
    hr_sbc_discontinuity(&o->decoder);
    return leave(o, HR_AUDIO_OK);
}

static int acquire(struct hr_audio_owner *o)
{
    uint8_t *base = 0;
    int length;
    hr_bt_resident_irq_local_disable();
    length = hr_audio_sdk_get_packet_nowait(&base);
    if (base) {
        if (length > 0 && (unsigned)length <= sizeof o->packet)
            memcpy(o->packet, base, (unsigned)length);
        /* Even a malformed acquired length does not leak the original base. */
        a2dp_media_free_packet(base);
        ++o->released;
    }
    hr_bt_resident_irq_local_enable();
    if (!base) return length > 0 ? HR_AUDIO_CONTRACT : length;
    ++o->packets;
    if (length <= 0 || (unsigned)length > sizeof o->packet) {
        ++o->oversize;
        (void)hr_bt_media_discontinuity(&o->media);
        return HR_BT_MEDIA_BAD_PACKET;
    }
    return hr_bt_media_accept(&o->media, o->packet, (unsigned)length);
}

int hr_audio_owner_work(struct hr_audio_owner *o, uint32_t generation)
{
    struct hr_sbc_frame info;
    unsigned decoded = 0, packets = 0, samples = 0;
    int result = enter(o);
    if (result) return result;
    if (!o->running || generation != o->generation) {
        ++o->stale;
        return leave(o, HR_AUDIO_STALE);
    }
    if (output_ready) {
        result = output_ready();
        if (result) return leave(o, result);
    }
    /* Minimum SBC frame is 4 blocks * 4 subbands =16 source samples. Bound
     * both sample work and frame overhead, rather than one frame per timer. */
    while (decoded < HR_AUDIO_WORK_FRAMES && samples < HR_AUDIO_WORK_SAMPLES) {
        result = hr_bt_media_peek(&o->media, &info);
        if (result == HR_BT_MEDIA_EMPTY) {
            if (packets == HR_AUDIO_WORK_PACKETS) break;
            ++packets;
            result = acquire(o);
            if (result < 0) break;
            if (!o->media.frames) {
                /* A consumed fragment/stale packet can be followed immediately;
                 * no packet leaves the SDK out-pointer NULL and returns zero. */
                if (result == HR_BT_MEDIA_FRAGMENT || result == HR_BT_MEDIA_STALE) continue;
                break;
            }
            continue;
        }
        if (result) break;
        if (o->media.reset_pending) {
            /* Leave one epoch for stop even after an indefinitely long stream. */
            if (o->handoff->epoch >= UINT32_MAX - 1) { result = HR_AUDIO_EXHAUSTED; break; }
            result = hr_audio_handoff_control(o->handoff, 1, o->media.source_hz);
            if (result) break;
        }
        result = hr_audio_handoff_room(o->handoff, o->handoff->epoch, info.samples);
        if (result) {
            if (result == HR_AUDIO_FULL) ++o->backpressure;
            break;
        }
        result = hr_bt_media_decode(&o->media, &o->decoder, &o->scratch);
        if (result) break;
        result = hr_audio_handoff_publish(o->handoff, o->handoff->epoch,
            o->scratch.stereo, o->scratch.frames);
        if (result) break;
        ++decoded;
        samples += o->scratch.frames;
    }
    o->decoded += decoded;
    o->samples += samples;
    return leave(o, result);
}
