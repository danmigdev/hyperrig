/* Serialized SBC-to-PCM handoff. No radio, OS or audio-device ownership. */
#ifndef HYPERRIG_BT_AUDIO_FEED_H
#define HYPERRIG_BT_AUDIO_FEED_H
#include "sbc.h"
#include "pcm.h"

enum {
    HR_BT_FEED_OK = 0,
    HR_BT_FEED_INVALID = -1,
    HR_BT_FEED_BACKPRESSURE = -2,
    HR_BT_FEED_STOPPED = -3,
    HR_BT_FEED_BAD_FRAME = -4,
    HR_BT_FEED_WRONG_RATE = -5,
    HR_BT_FEED_DECODE_ERROR = -6,
    HR_BT_FEED_QUEUE_ERROR = -7
};

/* The owner serializes this entire call with ALL decoder/queue operations.
 * Supply one complete standard-SBC frame and separate initialized decoder,
 * initialized PCM queue, and scratch PCM storage. No regions may overlap.
 *
 * Capacity is checked BEFORE decoding. BACKPRESSURE does not advance codec
 * history, alter scratch, consume input or modify queue cursors; retry the same
 * frame after rendering has made room. No borrowed input is retained on return.
 * Success decodes and copies the whole frame into the queue exactly once.
 * Errors never enqueue PCM. Header/decode errors invalidate decoder history;
 * the owner decides whether to rebuffer/fade the stream. A rate mismatch is
 * rejected without reconfiguration; only the real stream owner changes rate.
 * This function neither parses RTP/fragmentation nor proves negotiated A2DP
 * capabilities, transport sequencing, synchronization or hardware timing. */
int hr_bt_feed_sbc(struct hr_sbc_decoder *decoder, struct hr_bt_pcm *queue,
                   struct hr_sbc_pcm *scratch, const uint8_t *frame, unsigned bytes);
#endif
