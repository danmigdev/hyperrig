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
#ifdef HYPERRIG_PROBE
/* A trial build that measures (firmware/ultrarig/mini/product/probe.c, PROBE MUSIC), never a release: the time a frame's
 * decoding takes and the time a half block's mixing takes (audio_handoff.c), by the counter the capture engine times
 * itself with. Four words each: how many, the sum, the least (0: none yet), the most. A decoding that the sound's own
 * work interrupts counts whole, so the least is the figure of the decoding alone. The words are probe.c's, and the
 * code stays inside the functions that the link already places. */
extern uint32_t hr_audio_probe_time[8];
/* How long the decodings took, in eight classes (under 12, 16, 24, 48, 96, 192, 384 thousand ticks, and more); and the
 * same in four classes (under 12, 24, 96, more) for the one frame in sixteen that is decoded with this core's interrupts
 * off, which tells a decoding that is interrupted from one that runs slowly. */
extern uint32_t hr_audio_probe_hist[12];
/* The packets as they come from the source: the longest time between two that the first core took, how many of those
 * times were over 1,900,000 ticks (about 30 ms, what the output's queue holds), and when the last came. A gap here with
 * an underrun is the link's; an underrun without one is the pedal's. */
extern uint32_t hr_audio_probe_gap[3];
/* [2] the longest time between two runs of the timer work below while a stream is on, which is how long the task that moves
 * the packets was kept from the processor; [4] when it last ran, 0 before the first run of a stream. */
extern uint32_t hr_audio_probe_more[5];
#define PROBE_NOW() (*(volatile uint32_t *)0x10704u)
static inline __attribute__((always_inline)) void probe_took(uint32_t from)
{
    uint32_t took = PROBE_NOW() - from, *t = hr_audio_probe_time;
    ++t[0];
    t[1] += took;
    if (!t[2] || took < t[2]) t[2] = took;
    if (took > t[3]) t[3] = took;
    ++hr_audio_probe_hist[took < 12000 ? 0 : took < 16000 ? 1 : took < 24000 ? 2 : took < 48000 ? 3 : took < 96000 ? 4 :
                          took < 192000 ? 5 : took < 384000 ? 6 : 7];
}
#endif
static int (*output_ready)(void);

/* A word that the other core reads is written, then this: the write is out before this core reads the other's word. */
#ifdef HYPERRIG_AUDIO_NATIVE_TEST
#define sync() ((void)0)
#else
#define sync() __asm__ volatile("csync" ::: "memory")
#endif
#define RING_MASK (HR_AUDIO_RING_BYTES - 1u)
/* How long stop waits for the second core to leave the frame it is in: a frame takes a fraction of a millisecond, and
 * this many looks are tens of milliseconds. */
#define QUIET_LOOKS 1000000u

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

/* What the ring holds, said in frames to the playback (pcm.upstream), which keeps a reserve there. From either core,
 * after it moved its end of the ring: the last word wins, and each is right to within a packet. */
static inline __attribute__((always_inline)) void upstream(struct hr_audio_owner *o)
{
    uint32_t frames = (o->ring_head - o->ring_tail) * (o->frames_per_byte_q8 ? o->frames_per_byte_q8 : 268u) >> 8;
    if (o->handoff)
        o->handoff->pcm.upstream = frames > HR_BT_PCM_UPSTREAM_MAX ? HR_BT_PCM_UPSTREAM_MAX : frames;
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
    o->ring_head = o->ring_tail = 0;
    o->frames_per_byte_q8 = o->measured_bytes = o->measured_samples = 0;
    upstream(o);
    o->stream = o->decoding = 0;
    o->reset_asked = o->reset_done = o->epoch = 0;
    o->reset_waiting = o->source_hz = 0;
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
    /* Stop left the second core out of the stream, and nothing lets it in before the end of this function. */
    if (o->stream || o->decoding) return leave(o, HR_AUDIO_BUSY);
    if (hr_bt_media_init(&o->media, codec)) return leave(o, HR_AUDIO_INVALID);
    hr_sbc_discontinuity(&o->decoder);
    result = hr_audio_handoff_control(o->handoff, 1, o->media.source_hz);
    if (result) return leave(o, result);
    o->source_hz = o->media.source_hz;
    o->epoch = o->handoff->epoch;
    o->ring_head = o->ring_tail = 0;
    o->frames_per_byte_q8 = o->measured_bytes = o->measured_samples = 0;
    upstream(o);
    o->reset_asked = o->reset_done = 0;
    o->reset_waiting = 0;
    ++o->generation;
    o->running = 1;
#ifdef HYPERRIG_PROBE
    hr_audio_probe_more[4] = 0;
#endif
    o->timer = hr_bt_resident_sys_timer_add((void *)(uintptr_t)o->generation, timer_work,
        HR_AUDIO_TIMER_MS);
    if (!o->timer) {
        o->running = 0;
        ++o->generation;
        (void)hr_audio_handoff_control(o->handoff, 0, o->source_hz);
        return leave(o, HR_AUDIO_TIMER);
    }
    sync();
    o->stream = 1;
    sync();
    return leave(o, HR_AUDIO_OK);
}

int hr_audio_owner_stop(struct hr_audio_owner *o)
{
    uint16_t timer;
    uint32_t looks = 0;
    int result = enter(o);
    if (result) return result;
    if (!o->running) return leave(o, HR_AUDIO_OK);
    /* The second core out first: it starts no other step, and the one it is in ends by itself. */
    o->stream = 0;
    sync();
    while (o->decoding) {
        if (++looks > QUIET_LOOKS) {
            o->stream = 1;
            sync();
            return leave(o, HR_AUDIO_BUSY);
        }
        sync();
    }
    result = hr_audio_handoff_control(o->handoff, 0, o->source_hz);
    if (result) {
        o->stream = 1;
        sync();
        return leave(o, result);
    }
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

/* The first core: one packet from the SDK into the ring, when the ring has room for the largest. */
static inline __attribute__((always_inline)) int acquire(struct hr_audio_owner *o)
{
    uint8_t *base = 0;
    int length;
    if (HR_AUDIO_RING_BYTES - (o->ring_head - o->ring_tail) < HR_AUDIO_PACKET_BYTES + 2u)
        return HR_AUDIO_FULL;
    hr_bt_resident_irq_local_disable();
    length = hr_audio_sdk_get_packet_nowait(&base);
    if (base) {
        /* An acquired packet of a wrong length leaves a record of length 0 (a loss) and is freed all the same. */
        unsigned bytes = length > 0 && (unsigned)length <= HR_AUDIO_PACKET_BYTES ? (unsigned)length : 0u;
        uint32_t at = o->ring_head;
        unsigned first;
        o->ring[at & RING_MASK] = (uint8_t)bytes;
        o->ring[(at + 1u) & RING_MASK] = (uint8_t)(bytes >> 8);
        at += 2u;
        first = HR_AUDIO_RING_BYTES - (at & RING_MASK);
        if (first > bytes) first = bytes;
        memcpy(o->ring + (at & RING_MASK), base, first);
        memcpy(o->ring, base + first, bytes - first);
        a2dp_media_free_packet(base);
        ++o->released;
        sync();
        o->ring_head = at + bytes;
        sync();
        upstream(o);
    }
    hr_bt_resident_irq_local_enable();
    if (!base) return length > 0 ? HR_AUDIO_CONTRACT : length < 0 ? length : HR_AUDIO_EMPTY;
#ifdef HYPERRIG_PROBE
    {
        uint32_t now = PROBE_NOW(), gap = now - hr_audio_probe_gap[2];
        if (hr_audio_probe_gap[2]) {
            if (gap > hr_audio_probe_gap[0]) hr_audio_probe_gap[0] = gap;
            if (gap > 1900000u) ++hr_audio_probe_gap[1];
        }
        hr_audio_probe_gap[2] = now ? now : 1u;
    }
#endif
    ++o->packets;
    if (length <= 0 || (unsigned)length > HR_AUDIO_PACKET_BYTES) ++o->oversize;
    return HR_AUDIO_OK;
}

int hr_audio_owner_work(struct hr_audio_owner *o, uint32_t generation)
{
    unsigned packets = 0;
    int result = enter(o);
    if (result) return result;
    if (!o->running || generation != o->generation) {
        ++o->stale;
        return leave(o, HR_AUDIO_STALE);
    }
#ifdef HYPERRIG_PROBE
    {
        uint32_t now = PROBE_NOW(), gap = now - hr_audio_probe_more[4];
        if (hr_audio_probe_more[4] && gap > hr_audio_probe_more[2]) hr_audio_probe_more[2] = gap;
        hr_audio_probe_more[4] = now ? now : 1u;
    }
#endif
    if (output_ready) {
        result = output_ready();
        if (result) return leave(o, result);
    }
    if (o->reset_done != o->reset_asked) {
        /* The second core met a loss: the hand-over starts again here, where its control belongs, and the second
         * core decodes on under the new epoch. Leave one epoch for stop even after an indefinitely long stream. */
        uint32_t asked = o->reset_asked;
        if (o->handoff->epoch >= UINT32_MAX - 1) return leave(o, HR_AUDIO_EXHAUSTED);
        result = hr_audio_handoff_control(o->handoff, 1, o->source_hz);
        if (result) return leave(o, result);
        o->epoch = o->handoff->epoch;
        sync();
        o->reset_done = asked;
        sync();
    }
    do
        result = acquire(o);
    while (!result && ++packets < HR_AUDIO_WORK_PACKETS);
    hr_audio_decoder_kick();
    return leave(o, result < 0 ? result : HR_AUDIO_OK);
}

/* The second core, inside the stream: one step, which is a frame decoded and published, with the packet taken from the
 * ring first when the media holds none. Returns 1 when anything moved. */
static inline __attribute__((always_inline)) int step(struct hr_audio_owner *o)
{
    struct hr_sbc_frame info;
    uint32_t epoch;
    int moved = 0, result = hr_bt_media_peek(&o->media, &info);
    if (result == HR_BT_MEDIA_EMPTY) {
        uint32_t at = o->ring_tail;
        unsigned bytes, first;
        if (o->ring_head == at) return 0;
        bytes = (unsigned)o->ring[at & RING_MASK] | (unsigned)o->ring[(at + 1u) & RING_MASK] << 8;
        at += 2u;
        if (!bytes || bytes > HR_AUDIO_PACKET_BYTES) {
            /* A packet dropped by the first core. (A length that cannot be: nothing after it can be trusted.) */
            if (bytes) at = o->ring_head;
            (void)hr_bt_media_discontinuity(&o->media);
        } else {
            first = HR_AUDIO_RING_BYTES - (at & RING_MASK);
            if (first > bytes) first = bytes;
            memcpy(o->packet, o->ring + (at & RING_MASK), first);
            memcpy(o->packet + first, o->ring, bytes - first);
            at += bytes;
            (void)hr_bt_media_accept(&o->media, o->packet, bytes);
        }
        sync();
        o->ring_tail = at;
        sync();
        if (at - o->measured_bytes >= 4096u) {         /* 640 frames in some 610 bytes with a phone's usual SBC */
            uint32_t q8 = (o->samples - o->measured_samples) * 256u / (at - o->measured_bytes);
            if (q8 >= 64u && q8 <= 4096u) o->frames_per_byte_q8 = q8;
            o->measured_bytes = at;
            o->measured_samples = o->samples;
        }
        upstream(o);
        moved = 1;
        result = hr_bt_media_peek(&o->media, &info);
        if (result == HR_BT_MEDIA_EMPTY) return 1;     /* a fragment, a stale packet or a loss: the next step goes on */
    }
    if (result)                                        /* what waits is no frame: dropped, as a loss */
        return hr_bt_media_discontinuity(&o->media) == HR_BT_MEDIA_OK;
    if (o->media.reset_pending) {
        if (!o->reset_waiting) {
            o->reset_waiting = 1;
            o->reset_asked = o->reset_asked + 1u;
            sync();
            return moved;
        }
        if (o->reset_done != o->reset_asked) return moved;
        o->reset_waiting = 0;
    }
    epoch = o->epoch;
    result = hr_audio_handoff_room(o->handoff, epoch, info.samples);
    if (result) {
        if (result == HR_AUDIO_FULL) ++o->backpressure;
        return moved;
    }
#ifdef HYPERRIG_PROBE
    uint32_t probe_from, probe_off = !(o->decoded & 15u);
    if (probe_off) hr_bt_resident_irq_local_disable();
    probe_from = PROBE_NOW();
#endif
    result = hr_bt_media_decode(&o->media, &o->decoder, &o->scratch);
#ifdef HYPERRIG_PROBE
    if (probe_off) {
        uint32_t took = PROBE_NOW() - probe_from;
        hr_bt_resident_irq_local_enable();
        ++hr_audio_probe_hist[8u + (took < 12000 ? 0u : took < 24000 ? 1u : took < 96000 ? 2u : 3u)];
    } else if (!result) {
        probe_took(probe_from);
    }
#endif
    if (result) return result == HR_BT_MEDIA_DECODE_ERROR;      /* the media dropped what it held: a loss */
    result = hr_audio_handoff_publish(o->handoff, epoch, o->scratch.stereo, o->scratch.frames);
    if (result) return 1;                              /* decoded for an epoch that ended meanwhile: the frame is gone */
    ++o->decoded;
    o->samples += o->scratch.frames;
    return 1;
}

int hr_audio_owner_turn(struct hr_audio_owner *o)
{
    int did = 0;
    if (!o || o->tag != OWNER_TAG || !hr_audio_decoder_context()) return 0;
    o->decoding = 1;
    sync();
    if (o->stream) did = step(o);
    sync();
    o->decoding = 0;
    sync();
    return did;
}
