/* Bounded standard-SBC frame decoding for the Bluetooth music input.
 * This component does not pair a phone, own the radio or drive audio hardware. */
#ifndef HYPERRIG_BT_AUDIO_SBC_H
#define HYPERRIG_BT_AUDIO_SBC_H

#include <stdint.h>
#include "oi_codec_sbc.h"

enum {
    HR_SBC_OK = 0,
    HR_SBC_INVALID = -1,
    HR_SBC_BAD_FRAME = -2,
    HR_SBC_DECODE_ERROR = -3,
    HR_SBC_MAX_FRAME = 524,
    HR_SBC_MAX_SAMPLES = 128,
    HR_SBC_LOOKAHEAD = 8
};

struct hr_sbc_frame {
    unsigned bytes, sample_rate, samples, channels, mode, subbands, format;
};

struct hr_sbc_pcm {
    unsigned sample_rate, frames;
    int16_t stereo[2 * HR_SBC_MAX_SAMPLES];
};

/* Persistent caller-owned storage. Do not copy/move an initialized instance.
 * The decoder's input lookahead and PCM writes never reach caller memory. */
struct hr_sbc_decoder {
    OI_CODEC_SBC_DECODER_CONTEXT context;
    OI_CODEC_SBC_CODEC_DATA_STEREO workspace;
    union {
        uint32_t alignment[(HR_SBC_MAX_FRAME + HR_SBC_LOOKAHEAD) / 4];
        uint8_t bytes[HR_SBC_MAX_FRAME + HR_SBC_LOOKAHEAD];
    } encoded;
    union {
        uint32_t alignment[HR_SBC_MAX_SAMPLES];
        int16_t samples[2 * HR_SBC_MAX_SAMPLES];
    } decoded;
    unsigned initialized, have_format, format;
};

/* Validates header fields and a complete frame's length. Additional bytes may
 * follow the first frame; frame.bytes identifies its boundary. CRC validation
 * belongs to decode. Only standard SBC (0x9c), never mSBC/enhanced/AAC. */
int hr_sbc_frame_info(const uint8_t *data, unsigned bytes, struct hr_sbc_frame *frame);
int hr_sbc_init(struct hr_sbc_decoder *decoder);
void hr_sbc_discontinuity(struct hr_sbc_decoder *decoder);

/* Decode exactly one complete frame, with at most 128 stereo sample frames.
 * A mono frame is duplicated to stereo. On any failure output is untouched.
 * Input/output must not overlap each other or decoder storage. A failed frame
 * resets filter history before the next accepted frame; format changes do too.
 * Serialized worker/control-task use only, not a radio ISR or sample interrupt.
 * The A2DP owner must separately enforce negotiated codec capabilities, packet
 * sequencing, buffering/backpressure and the final output sample rate. */
int hr_sbc_decode(struct hr_sbc_decoder *decoder, const uint8_t *data, unsigned bytes,
                   struct hr_sbc_pcm *output);

#endif
