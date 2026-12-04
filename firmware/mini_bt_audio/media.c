/* A2DP 1.3.2 sections 4.3.2-4.3.4; complete SBC frames enter feed.c unchanged. */
#include "media.h"
#include <string.h>

#define MEDIA_TAG UINT32_C(0x48524d31)

static int overlap(const void *a, unsigned an, const void *b, unsigned bn)
{
    uintptr_t x = (uintptr_t)a, y = (uintptr_t)b;
    if (x > UINTPTR_MAX - an || y > UINTPTR_MAX - bn)
        return 1;
    return x >= y ? x - y < bn : y - x < an;
}

static uint32_t be32(const uint8_t *p)
{
    return (uint32_t)p[0] << 24 | (uint32_t)p[1] << 16 | (uint32_t)p[2] << 8 | p[3];
}

static int selected(unsigned bits, unsigned high)
{
    unsigned n;
    for (n = 0; high; ++n, high >>= 1)
        if (bits == high)
            return (int)n;
    return -1;
}

static int valid(const struct hr_bt_media *s)
{
    return s && s->tag == MEDIA_TAG && s->bytes <= HR_BT_MEDIA_CAPACITY &&
        s->cursor <= s->bytes && s->frames <= HR_BT_MEDIA_MAX_FRAMES &&
        s->fragment_remaining <= 15 && !(s->frames && s->fragment_remaining) &&
        (!s->fragment_remaining || (s->bytes <= HR_SBC_MAX_FRAME && !s->cursor)) &&
        s->format <= 255 && s->min_bitpool >= 2 && s->min_bitpool <= s->max_bitpool &&
        s->max_bitpool <= 250 && s->next_sequence <= 65535 && s->payload_type <= 127 &&
        s->have_identity <= 1 && s->have_sequence <= 1 && s->have_timestamp <= 1 && s->reset_pending <= 1;
}

int hr_bt_media_init(struct hr_bt_media *s, const uint8_t codec[4])
{
    static const unsigned rates[] = {16000, 32000, 44100, 48000};
    int rate, mode, blocks, subbands, allocation;
    unsigned maximum, format;
    if (!s || !codec || overlap(s, sizeof *s, codec, 4))
        return HR_BT_MEDIA_INVALID;
    rate = selected(codec[0] & 0xf0, 0x80);
    mode = selected(codec[0] & 0x0f, 8);
    blocks = selected(codec[1] & 0xf0, 0x80);
    subbands = selected(codec[1] & 0x0c, 8);
    allocation = selected(codec[1] & 3, 2);
    if (rate < 0 || rate > 3 || mode < 0 || blocks < 0 || blocks > 3 ||
        subbands < 0 || subbands > 1 || allocation < 0 || allocation > 1)
        return HR_BT_MEDIA_BAD_CODEC;
    maximum = (mode < 2 ? 16u : 32u) * (subbands ? 8u : 4u);
    if (codec[2] < 2 || codec[2] > codec[3] || codec[3] > 250 || codec[3] > maximum)
        return HR_BT_MEDIA_BAD_CODEC;
    format = (unsigned)rate << 6 | (unsigned)blocks << 4 | (unsigned)mode << 2 |
             (allocation ? 0u : 2u) | (unsigned)subbands;
    memset(s, 0, sizeof *s);
    s->tag = MEDIA_TAG;
    s->source_hz = rates[rate];
    s->format = format;
    s->min_bitpool = codec[2];
    s->max_bitpool = codec[3];
    s->reset_pending = 1;
    return HR_BT_MEDIA_OK;
}

static void drop(struct hr_bt_media *s)
{
    s->bytes = s->cursor = s->frames = s->fragment_remaining = 0;
    s->have_timestamp = 0;
    s->reset_pending = 1;
}

int hr_bt_media_discontinuity(struct hr_bt_media *s)
{
    if (!valid(s))
        return HR_BT_MEDIA_INVALID;
    drop(s);
    s->have_sequence = 0;
    return HR_BT_MEDIA_OK;
}

static int reject(struct hr_bt_media *s, int error)
{
    drop(s);
    return error;
}

static int check_frames(const struct hr_bt_media *s, const uint8_t *p, unsigned bytes,
                        unsigned frames, unsigned *samples)
{
    struct hr_sbc_frame info;
    unsigned i, position = 0, total = 0;
    for (i = 0; i < frames; ++i) {
        if (hr_sbc_frame_info(p + position, bytes - position, &info) != HR_SBC_OK)
            return HR_BT_MEDIA_BAD_PACKET;
        if (p[position + 1] != s->format || p[position + 2] < s->min_bitpool ||
            p[position + 2] > s->max_bitpool || info.sample_rate != s->source_hz ||
            info.bytes * 8u * info.sample_rate > (info.channels == 1 ? 320000u : 512000u) * info.samples)
            return HR_BT_MEDIA_BAD_CODEC;
        position += info.bytes;
        total += info.samples;
    }
    if (position != bytes)
        return HR_BT_MEDIA_BAD_PACKET;
    *samples = total;
    return HR_BT_MEDIA_OK;
}

int hr_bt_media_accept(struct hr_bt_media *s, const uint8_t *packet, unsigned bytes)
{
    unsigned header, end = bytes, payload_bytes, sequence, distance, flags, count, samples = 0;
    unsigned fragment, start, last;
    uint32_t timestamp, ssrc;
    const uint8_t *payload;
    int result;
    if (!valid(s) || !packet || overlap(s, sizeof *s, packet, bytes))
        return HR_BT_MEDIA_INVALID;
    if (s->frames)
        return HR_BT_MEDIA_BACKPRESSURE;
    if (bytes < 12 || (packet[0] & 0xc0) != 0x80)
        return reject(s, HR_BT_MEDIA_BAD_PACKET);
    sequence = (unsigned)packet[2] << 8 | packet[3];
    timestamp = be32(packet + 4);
    ssrc = be32(packet + 8);
    if (s->have_identity && (s->ssrc != ssrc || s->payload_type != (packet[1] & 0x7f)))
        return reject(s, HR_BT_MEDIA_BAD_PACKET);
    distance = (sequence - s->next_sequence) & 65535u;
    /* Identifiable stale traffic must not invalidate an in-progress frame,
     * even when its payload is damaged or incomplete. */
    if (s->have_sequence && distance >= 32768u)
        return HR_BT_MEDIA_STALE;
    if (bytes < 13 || (packet[0] & 0x10) || (packet[1] & 0x80) || (packet[1] & 0x7f) < 96)
        return reject(s, HR_BT_MEDIA_BAD_PACKET);
    header = 12u + 4u * (packet[0] & 15u);
    if (header >= bytes)
        return reject(s, HR_BT_MEDIA_BAD_PACKET);
    if (packet[0] & 0x20) {
        unsigned padding = packet[bytes - 1];
        if (!padding || padding >= bytes - header)
            return reject(s, HR_BT_MEDIA_BAD_PACKET);
        end -= padding;
    }
    flags = packet[header++];
    count = flags & 15u;
    fragment = flags & 0x80u;
    start = flags & 0x40u;
    last = flags & 0x20u;
    payload = packet + header;
    payload_bytes = end - header;
    if (!count || !payload_bytes || (!fragment && (start || last)) ||
        (fragment && ((start && last) || (last ? count != 1 : count < 2))))
        return reject(s, HR_BT_MEDIA_BAD_PACKET);
    if (s->have_sequence && distance)
        drop(s);
    if (!fragment || start) {
        if (s->fragment_remaining || (s->have_timestamp && timestamp != s->next_timestamp))
            drop(s);
        if (payload_bytes > (fragment ? HR_SBC_MAX_FRAME : HR_BT_MEDIA_CAPACITY))
            return reject(s, HR_BT_MEDIA_BAD_PACKET);
        if (!fragment) {
            result = check_frames(s, payload, payload_bytes, count, &samples);
            if (result != HR_BT_MEDIA_OK)
                return reject(s, result);
        }
        memcpy(s->encoded, payload, payload_bytes);
        s->bytes = payload_bytes;
        s->cursor = 0;
        s->frames = fragment ? 0 : count;
        s->fragment_remaining = fragment ? count : 0;
        s->fragment_timestamp = timestamp;
        s->fragment_packet_bytes = bytes;
    } else {
        if (!s->fragment_remaining || count + 1 != s->fragment_remaining ||
            timestamp != s->fragment_timestamp || (!last && bytes != s->fragment_packet_bytes) ||
            payload_bytes > HR_SBC_MAX_FRAME - s->bytes)
            return reject(s, HR_BT_MEDIA_BAD_PACKET);
        memcpy(s->encoded + s->bytes, payload, payload_bytes);
        s->bytes += payload_bytes;
        s->fragment_remaining = count;
        if (last) {
            result = check_frames(s, s->encoded, s->bytes, 1, &samples);
            if (result != HR_BT_MEDIA_OK)
                return reject(s, result);
            s->fragment_remaining = 0;
            s->frames = 1;
        }
    }
    s->ssrc = ssrc;
    s->payload_type = packet[1] & 0x7f;
    s->have_identity = s->have_sequence = 1;
    s->next_sequence = (sequence + 1) & 65535u;
    if (!s->fragment_remaining) {
        s->next_timestamp = timestamp + samples;
        s->have_timestamp = 1;
    }
    return s->fragment_remaining ? HR_BT_MEDIA_FRAGMENT : HR_BT_MEDIA_OK;
}

int hr_bt_media_peek(const struct hr_bt_media *s, struct hr_sbc_frame *frame)
{
    if (!valid(s) || !frame || overlap(s, sizeof *s, frame, sizeof *frame))
        return HR_BT_MEDIA_INVALID;
    if (!s->frames) return HR_BT_MEDIA_EMPTY;
    return hr_sbc_frame_info(s->encoded + s->cursor, s->bytes - s->cursor, frame) == HR_SBC_OK ?
        HR_BT_MEDIA_OK : HR_BT_MEDIA_BAD_PACKET;
}

int hr_bt_media_decode(struct hr_bt_media *s, struct hr_sbc_decoder *decoder,
    struct hr_sbc_pcm *scratch)
{
    struct hr_sbc_frame frame;
    int result;
    if (!valid(s) || !decoder || !scratch || decoder->initialized != 1 ||
        overlap(s, sizeof *s, decoder, sizeof *decoder) ||
        overlap(s, sizeof *s, scratch, sizeof *scratch) ||
        overlap(decoder, sizeof *decoder, scratch, sizeof *scratch))
        return HR_BT_MEDIA_INVALID;
    result = hr_bt_media_peek(s, &frame);
    if (result != HR_BT_MEDIA_OK) return result;
    if (s->reset_pending) {
        hr_sbc_discontinuity(decoder);
        s->reset_pending = 0;
    }
    if (hr_sbc_decode(decoder, s->encoded + s->cursor, frame.bytes, scratch) != HR_SBC_OK) {
        hr_sbc_discontinuity(decoder);
        return reject(s, HR_BT_MEDIA_DECODE_ERROR);
    }
    s->cursor += frame.bytes;
    if (!--s->frames) s->bytes = s->cursor = 0;
    return HR_BT_MEDIA_OK;
}

int hr_bt_media_drain(struct hr_bt_media *s, struct hr_sbc_decoder *decoder,
                      struct hr_bt_pcm *pcm, struct hr_sbc_pcm *scratch)
{
    struct hr_sbc_frame frame;
    struct hr_bt_pcm_status status;
    int result;
    if (!valid(s) || !decoder || !pcm || !scratch || decoder->initialized != 1 ||
        overlap(s, sizeof *s, decoder, sizeof *decoder) || overlap(s, sizeof *s, pcm, sizeof *pcm) ||
        overlap(s, sizeof *s, scratch, sizeof *scratch) || overlap(decoder, sizeof *decoder, pcm, sizeof *pcm) ||
        overlap(decoder, sizeof *decoder, scratch, sizeof *scratch) || overlap(pcm, sizeof *pcm, scratch, sizeof *scratch) ||
        hr_bt_pcm_get_status(pcm, &status) != HR_BT_PCM_OK)
        return HR_BT_MEDIA_INVALID;
    if (!s->frames)
        return HR_BT_MEDIA_EMPTY;
    if (!status.enabled)
        return HR_BT_MEDIA_STOPPED;
    if (s->reset_pending) {
        if (hr_bt_pcm_start(pcm, s->source_hz) != HR_BT_PCM_OK)
            return HR_BT_MEDIA_INVALID;
        hr_sbc_discontinuity(decoder);
        s->reset_pending = 0;
    } else if (status.source_hz != s->source_hz) {
        return HR_BT_MEDIA_BAD_CODEC;
    }
    if (hr_sbc_frame_info(s->encoded + s->cursor, s->bytes - s->cursor, &frame) != HR_SBC_OK)
        return reject(s, HR_BT_MEDIA_BAD_PACKET);
    result = hr_bt_feed_sbc(decoder, pcm, scratch, s->encoded + s->cursor, frame.bytes);
    if (result == HR_BT_FEED_BACKPRESSURE)
        return HR_BT_MEDIA_BACKPRESSURE;
    if (result != HR_BT_FEED_OK) {
        hr_sbc_discontinuity(decoder);
        return reject(s, HR_BT_MEDIA_DECODE_ERROR);
    }
    s->cursor += frame.bytes;
    if (!--s->frames)
        s->bytes = s->cursor = 0;
    return HR_BT_MEDIA_OK;
}
