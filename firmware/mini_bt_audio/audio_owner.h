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

/* One persistent owner of the EXISTING CPU0 btstack task, not a new task.
 * Zero initialize before init; never free/move/reinitialize. Handoff is disjoint.
 * Maximum negotiated RTP packet size must be <=1024. Unsupported larger packets
 * are freed exactly once, counted and treated as a discontinuity, never truncated.
 * The SDK codec/channel remains SDK-owned. Successful stop is REQUIRED before
 * every close/reuse/reconfiguration; callers must not ignore a rejected stop.
 * Start follows genuine SDK codec/channel open with the four selected SBC bytes.
 * No event hook, task creation, queue pump, radio start or IIS registration is
 * installed by this component. Control callers from other tasks are rejected.
 * Integration must keep ALL Bluetooth task/radio/channel users on CPU0 and
 * verify SDK get/free lock and RX-service latency before enabling acquisition.
 * wait=0 removes the semaphore wait, NOT SDK internal byte locks/list work.
 * TWS, mutual scheduling and LMP info logging must remain disabled; the derived
 * getter rejects those policies. Builds must put the verified zero-bit read
 * derivative from tools/bt_sbc_derivation.py before original decoder includes;
 * original SDK/decoder input artifacts remain immutable. */
struct hr_audio_owner {
    uint32_t tag, generation, running, busy;
    uint32_t packets, released, oversize, decoded, samples, backpressure, stale;
    int last_error;
    uint16_t timer;
    struct hr_audio_handoff *handoff;
    struct hr_bt_media media;
    struct hr_sbc_decoder decoder;
    /* acquire() copies the borrowed packet into media before work() can
     * decode PCM. Publication copies PCM to the IRQ handoff before the next
     * acquire(). The same worker owns both operations. */
    union {
        struct hr_sbc_pcm scratch;
        uint8_t packet[HR_AUDIO_PACKET_BYTES];
    };
};

int hr_audio_owner_init(struct hr_audio_owner *owner, struct hr_audio_handoff *handoff,
    unsigned target_ms);
/* Set while stopped. Called on btstack before any acquisition or decode. */
int hr_audio_owner_set_output_guard(struct hr_audio_owner *owner, int (*ready)(void));
int hr_audio_owner_start(struct hr_audio_owner *owner, const uint8_t codec[4]);
int hr_audio_owner_stop(struct hr_audio_owner *owner);
/* Explicit generation token permits testing queued stale work; normal work is
 * driven by the genuine system timer registered by start on btstack itself. */
int hr_audio_owner_work(struct hr_audio_owner *owner, uint32_t generation);

/* NEW derived function added inside the original a2dp_media_codec LLVM module
 * BEFORE SDK LTO. Never alias the existing blocking getter. It shares that
 * module's current_conn/channel. No implementation fallback is provided here. */
int hr_audio_sdk_get_packet_nowait(uint8_t **packet);
#endif
