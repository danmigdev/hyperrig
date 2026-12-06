#ifndef HYPERRIG_AUDIO_OWNER_H
#define HYPERRIG_AUDIO_OWNER_H
#include "audio_handoff.h"
#include "media.h"

#ifdef HYPERRIG_MINI_PRODUCT_AUDIO
#define HR_AUDIO_PACKET_BYTES HR_BT_OWNER_RTP_BYTES
#else
#define HR_AUDIO_PACKET_BYTES 1024u
#endif
#define HR_AUDIO_WORK_FRAMES 32u
#define HR_AUDIO_WORK_PACKETS 32u
#define HR_AUDIO_WORK_SAMPLES 512u
#define HR_AUDIO_TIMER_MS 2u

/* One persistent owner. Its control (init, start, stop, the timer's work) belongs to the EXISTING CPU0 btstack task,
 * not to a new task; the decoding belongs to the second core's worker (hr_audio_owner_turn, see the structure below).
 * Zero initialize before init; never free/move/reinitialize. Handoff is disjoint.
 * Maximum negotiated RTP packet size must be <=1024. Unsupported larger packets
 * are freed exactly once, counted and treated as a discontinuity, never truncated.
 * The SDK codec/channel remains SDK-owned. Successful stop is REQUIRED before
 * every close/reuse/reconfiguration; callers must not ignore a rejected stop.
 * Start follows genuine SDK codec/channel open with the four selected SBC bytes.
 * No event hook, task creation, queue pump, radio start or IIS registration is
 * installed by this component. Control callers from other tasks are rejected, and so is a decoding call that does not
 * come from a task of the second core.
 * Integration must keep ALL Bluetooth task/radio/channel users on CPU0 and
 * verify SDK get/free lock and RX-service latency before enabling acquisition.
 * wait=0 removes the semaphore wait, NOT SDK internal byte locks/list work.
 * TWS, mutual scheduling and LMP info logging must remain disabled; the derived
 * getter rejects those policies. Builds must put the verified zero-bit read
 * derivative from tools/bt_sbc_derivation.py before original decoder includes;
 * original SDK/decoder input artifacts remain immutable. */
/* The decoding runs on the second core. The first core's part (the btstack task: init, start, stop, the timer's work)
 * takes the packets from the SDK into `ring` and controls the hand-over; the second core's part (hr_audio_owner_turn,
 * called by the application's worker of that core) takes them from the ring, parses, decodes and publishes the PCM.
 * - ring: records of a 16-bit length and a packet's bytes; length 0 says a packet was dropped there. ring_head counts
 *   the bytes the first core has written, ring_tail those the second has taken; neither is ever written by the other.
 * - stream and decoding: the second core raises `decoding` and then reads `stream` before it touches the media, the
 *   decoder or the scratch, and lowers `decoding` when it is out; the first core lowers `stream` and then waits for
 *   `decoding` to be down before start or stop touch them. One of the two always sees the other.
 * - reset_asked and reset_done: after a loss the second core asks (it counts reset_asked up) and decodes on only when
 *   the first core has started the hand-over again and said so (reset_done = reset_asked, `epoch` the new one).
 * The first eleven words keep their places: the console reads running, packets and samples by index. */
#define HR_AUDIO_RING_BYTES 8192u
struct hr_audio_owner {
    uint32_t tag, generation, running, busy;
    uint32_t packets, released, oversize, decoded, samples, backpressure, stale;
    int last_error;
    uint16_t timer;
    struct hr_audio_handoff *handoff;
    volatile uint32_t ring_head, ring_tail;
    volatile uint32_t stream, decoding;
    volatile uint32_t reset_asked, reset_done, epoch;
    uint32_t reset_waiting, source_hz;
    struct hr_bt_media media;
    struct hr_sbc_decoder decoder;
    /* The second core copies a packet out of the ring here for the media to take, and decodes a frame's PCM here
     * afterwards: the media holds the packet's bytes before any frame of it is decoded. */
    union {
        struct hr_sbc_pcm scratch;
        uint8_t packet[HR_AUDIO_PACKET_BYTES];
    };
    uint8_t ring[HR_AUDIO_RING_BYTES];
    /* After the ring, so that nothing before them moves: the frames a byte of the ring gives when it is decoded (in
     * 256ths, measured by the second core over the last bytes it took), for what the ring holds to be said in frames. */
    uint32_t frames_per_byte_q8, measured_bytes, measured_samples;
};
_Static_assert(!(HR_AUDIO_RING_BYTES & (HR_AUDIO_RING_BYTES - 1u)) && HR_AUDIO_RING_BYTES >= 2u * (HR_AUDIO_PACKET_BYTES + 2u),
               "the ring holds two of the largest packets");

int hr_audio_owner_init(struct hr_audio_owner *owner, struct hr_audio_handoff *handoff,
    unsigned target_ms);
/* Set while stopped. Called on btstack before any acquisition or decode. */
int hr_audio_owner_set_output_guard(struct hr_audio_owner *owner, int (*ready)(void));
int hr_audio_owner_start(struct hr_audio_owner *owner, const uint8_t codec[4]);
int hr_audio_owner_stop(struct hr_audio_owner *owner);
/* Explicit generation token permits testing queued stale work; normal work is
 * driven by the genuine system timer registered by start on btstack itself. */
int hr_audio_owner_work(struct hr_audio_owner *owner, uint32_t generation);
/* The second core only, never in an interrupt: at most one step (a packet taken from the ring, or a frame decoded and
 * published). Returns 1 when it did one, 0 when nothing can move now (no stream, nothing waiting, the hand-over full,
 * a restart not answered yet, or the wrong context). */
int hr_audio_owner_turn(struct hr_audio_owner *owner);
/* The application's: wakes the second core's worker when it sleeps (firmware/ultrarig/bt/music_core.c). Called by the
 * timer's work on the first core, every time it runs while a stream is on. */
void hr_audio_decoder_kick(void);

/* NEW derived function added inside the original a2dp_media_codec LLVM module
 * BEFORE SDK LTO. Never alias the existing blocking getter. It shares that
 * module's current_conn/channel. No implementation fallback is provided here. */
int hr_audio_sdk_get_packet_nowait(uint8_t **packet);
#endif
