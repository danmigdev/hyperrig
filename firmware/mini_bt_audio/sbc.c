/* Own bounds/ownership wrapper around the pinned public Bluedroid SBC decoder.
 * Frame lengths follow the standard SBC header, including dual-channel's
 * per-channel bitpool. No scheduler, dynamic allocation or hardware access. */
#include "sbc.h"

_Static_assert(sizeof(OI_INT16) == 2 && sizeof(OI_UINT32) == 4, "SBC integer widths");
_Static_assert(SBC_MAX_SAMPLES_PER_FRAME == HR_SBC_MAX_SAMPLES, "SBC sample bound");

int hr_sbc_frame_info(const uint8_t *data, unsigned bytes, struct hr_sbc_frame *frame)
{
    static const unsigned rates[] = {16000, 32000, 44100, 48000};
    struct hr_sbc_frame result;
    unsigned blocks, pool, audio_bits, maximum;
    if (!data || !frame || bytes < 4 || data[0] != 0x9c)
        return HR_SBC_BAD_FRAME;
    blocks = 4 * (1 + ((data[1] >> 4) & 3));
    result.sample_rate = rates[data[1] >> 6];
    result.mode = (data[1] >> 2) & 3;
    result.channels = result.mode ? 2 : 1;
    result.subbands = data[1] & 1 ? 8 : 4;
    result.samples = blocks * result.subbands;
    result.format = data[1] & 0xcd;
    pool = data[2];
    maximum = (result.mode < 2 ? 16 : 32) * result.subbands;
    if (pool < 2 || pool > 250 || pool > maximum)
        return HR_SBC_BAD_FRAME;
    audio_bits = blocks * pool * (result.mode < 2 ? result.channels : 1);
    if (result.mode == 3)
        audio_bits += result.subbands;
    result.bytes = 4 + result.subbands * result.channels / 2 + (audio_bits + 7) / 8;
    if (result.bytes > HR_SBC_MAX_FRAME || bytes < result.bytes)
        return HR_SBC_BAD_FRAME;
    *frame = result;
    return HR_SBC_OK;
}

static int reset_codec(struct hr_sbc_decoder *s, unsigned channels)
{
    unsigned i;
    /* DecoderReset clears its context but not the caller-supplied synthesis
     * history. Clear that history explicitly for deterministic stream restart. */
    for (i = 0; i < sizeof s->workspace.data / sizeof s->workspace.data[0]; ++i)
        s->workspace.data[i] = 0;
    return OI_CODEC_SBC_DecoderReset(&s->context, s->workspace.data,
                                    sizeof s->workspace, 2, (OI_UINT8)channels, FALSE) == OI_OK;
}

int hr_sbc_init(struct hr_sbc_decoder *s)
{
    if (!s)
        return HR_SBC_INVALID;
    s->initialized = s->have_format = s->format = 0;
    if (!reset_codec(s, 2))
        return HR_SBC_DECODE_ERROR;
    s->initialized = 1;
    return HR_SBC_OK;
}

void hr_sbc_discontinuity(struct hr_sbc_decoder *s)
{
    if (s && s->initialized == 1)
        s->have_format = 0;
}

static int overlap(const void *a, unsigned an, const void *b, unsigned bn)
{
    uintptr_t x = (uintptr_t)a, y = (uintptr_t)b;
    if (x > UINTPTR_MAX - an || y > UINTPTR_MAX - bn)
        return 1;
    return x >= y ? x - y < bn : y - x < an;
}

int hr_sbc_decode(struct hr_sbc_decoder *s, const uint8_t *data, unsigned bytes,
                   struct hr_sbc_pcm *output)
{
    struct hr_sbc_frame frame;
    const OI_BYTE *input;
    OI_UINT32 remaining, produced;
    OI_STATUS status;
    unsigned i;
    if (!s || s->initialized != 1 || !data || !output || bytes > HR_SBC_MAX_FRAME ||
        overlap(s, sizeof *s, data, bytes) || overlap(s, sizeof *s, output, sizeof *output) ||
        overlap(data, bytes, output, sizeof *output))
        return HR_SBC_INVALID;
    if (hr_sbc_frame_info(data, bytes, &frame) != HR_SBC_OK || frame.bytes != bytes) {
        s->have_format = 0;
        return HR_SBC_BAD_FRAME;
    }
    if (!s->have_format || s->format != frame.format) {
        s->have_format = 0;
        if (!reset_codec(s, frame.channels))
            return HR_SBC_DECODE_ERROR;
        s->format = frame.format;
    }
    for (i = 0; i < bytes; ++i)
        s->encoded.bytes[i] = data[i];
    /* The library's bit reader may prefetch beyond the last coded bit. The
     * validated frame is copied and followed by private zero lookahead. */
    for (; i < bytes + HR_SBC_LOOKAHEAD; ++i)
        s->encoded.bytes[i] = 0;
    input = s->encoded.bytes;
    remaining = bytes;
    produced = sizeof s->decoded;
    status = OI_CODEC_SBC_DecodeFrame(&s->context, &input, &remaining, s->decoded.samples, &produced);
    if (status != OI_OK || remaining || input != s->encoded.bytes + bytes ||
        produced != frame.samples * frame.channels * sizeof(int16_t)) {
        s->have_format = 0;
        return HR_SBC_DECODE_ERROR;
    }
    for (i = 0; i < frame.samples; ++i) {
        output->stereo[2 * i] = s->decoded.samples[frame.channels * i];
        output->stereo[2 * i + 1] = s->decoded.samples[frame.channels * i + (frame.channels == 2)];
    }
    output->sample_rate = frame.sample_rate;
    output->frames = frame.samples;
    s->have_format = 1;
    return HR_SBC_OK;
}
