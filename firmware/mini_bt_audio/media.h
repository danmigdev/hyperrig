/* Owned A2DP/SBC transport receiver. No radio, packet-release or locking API. */
#ifndef HYPERRIG_BT_AUDIO_MEDIA_H
#define HYPERRIG_BT_AUDIO_MEDIA_H

#include "feed.h"

#define HR_BT_MEDIA_MAX_FRAMES 15u
#ifdef HYPERRIG_MINI_PRODUCT_AUDIO
/* The transport accepts RTP packets up to this limit. A reassembled fragmented
 * packet holds exactly one SBC frame, including when it spans several packets. */
#define HR_BT_OWNER_RTP_BYTES 1024u
#define HR_BT_MEDIA_CAPACITY HR_BT_OWNER_RTP_BYTES
_Static_assert(HR_BT_MEDIA_CAPACITY >= HR_SBC_MAX_FRAME, "one fragmented SBC frame");
#else
#define HR_BT_MEDIA_CAPACITY (HR_BT_MEDIA_MAX_FRAMES * HR_SBC_MAX_FRAME)
#endif

enum {
    HR_BT_MEDIA_OK = 0,
    HR_BT_MEDIA_FRAGMENT = 1,
    HR_BT_MEDIA_EMPTY = 2,
    HR_BT_MEDIA_BACKPRESSURE = 3,
    HR_BT_MEDIA_STALE = 4,
    HR_BT_MEDIA_INVALID = -1,
    HR_BT_MEDIA_BAD_PACKET = -2,
    HR_BT_MEDIA_BAD_CODEC = -3,
    HR_BT_MEDIA_DECODE_ERROR = -4,
    HR_BT_MEDIA_STOPPED = -5
};

/* Fields are private. External serialization is required for every operation,
 * including init, acceptance, draining, PCM mixing and stream close/reconfigure.
 * Encoded bytes are owned here: no SDK packet pointer survives accept(). */
struct hr_bt_media {
    uint32_t tag, source_hz, ssrc, next_timestamp, fragment_timestamp;
    unsigned bytes, cursor, frames, fragment_remaining, fragment_packet_bytes;
    unsigned format, min_bitpool, max_bitpool, next_sequence, payload_type;
    unsigned have_identity, have_sequence, have_timestamp, reset_pending;
    uint8_t encoded[HR_BT_MEDIA_CAPACITY];
};

/* codec is the four negotiated SBC codec-information octets, not capability
 * masks: one selected frequency/mode/block/subband/allocation in each field.
 * Reinit on every new stream or reconfiguration. No content protection, RTP
 * header compression or AVDTP multiplexing may be negotiated for this path.
 * Invalid arguments leave storage unchanged; codec must not overlap storage. */
int hr_bt_media_init(struct hr_bt_media *media, const uint8_t codec[4]);

/* Input begins at the RTP header, unlike the SDK's stripped codec callback.
 * Accepts CSRCs/padding, rejects RTP extensions/marker/non-dynamic payload types,
 * validates SBC framing/configuration and reassembles bounded fragments. RFA
 * bits are ignored as required by A2DP. Loss resets fragment/decoder history;
 * stale/duplicate packets and BACKPRESSURE leave the receiver unchanged.
 * While frames await draining, do not acquire another SDK packet. No waiting
 * or decoding occurs here. Caller must keep input stable during this call and
 * free an acquired SDK packet exactly once using its original base pointer.
 * Copying here does not establish safety against concurrent SDK channel close. */
int hr_bt_media_accept(struct hr_bt_media *media, const uint8_t *packet, unsigned bytes);

/* Decode at most one frame through the real feed API. Success advances exactly
 * once; BACKPRESSURE retains that frame and does not advance codec history.
 * Stream/loss reset uses PCM start (discard/rebuffer with its existing fade)
 * only when PCM is already enabled. STOPPED never silently enables music.
 * The decoder must be initialized; all four objects must be disjoint. */
int hr_bt_media_drain(struct hr_bt_media *media, struct hr_sbc_decoder *decoder,
                      struct hr_bt_pcm *pcm, struct hr_sbc_pcm *scratch);

/* Decoder-only task path: no PCM access. Peek is side-effect-free; reserve
 * handoff capacity for frame.samples BEFORE decode. Decode consumes one frame
 * only on success and applies pending codec discontinuity. Existing drain and
 * its stop/backpressure behavior are unchanged. Objects must be disjoint. */
int hr_bt_media_peek(const struct hr_bt_media *media, struct hr_sbc_frame *frame);
int hr_bt_media_decode(struct hr_bt_media *media, struct hr_sbc_decoder *decoder,
    struct hr_sbc_pcm *scratch);

/* Explicitly discard pending/fragmented input on loss, cancellation or stop.
 * This marks a reset for the next drain; the owner separately stops PCM and
 * quiesces packet acquisition before closing/replacing the SDK channel. */
int hr_bt_media_discontinuity(struct hr_bt_media *media);

#endif
