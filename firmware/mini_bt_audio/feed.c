/* Check queue capacity before advancing the stateful SBC decoder. */
#include "feed.h"

static int overlap(const void *a, unsigned an, const void *b, unsigned bn)
{
    uintptr_t x = (uintptr_t)a, y = (uintptr_t)b;
    if (x > UINTPTR_MAX - an || y > UINTPTR_MAX - bn)
        return 1;
    return x >= y ? x - y < bn : y - x < an;
}

int hr_bt_feed_sbc(struct hr_sbc_decoder *decoder, struct hr_bt_pcm *queue,
                   struct hr_sbc_pcm *scratch, const uint8_t *frame, unsigned bytes)
{
    struct hr_sbc_frame info;
    struct hr_bt_pcm_status status;
    int result;
    if (!decoder || !queue || !scratch || !frame || bytes > HR_SBC_MAX_FRAME ||
        overlap(decoder, sizeof *decoder, queue, sizeof *queue) ||
        overlap(decoder, sizeof *decoder, scratch, sizeof *scratch) ||
        overlap(decoder, sizeof *decoder, frame, bytes) ||
        overlap(queue, sizeof *queue, scratch, sizeof *scratch) ||
        overlap(queue, sizeof *queue, frame, bytes) ||
        overlap(scratch, sizeof *scratch, frame, bytes))
        return HR_BT_FEED_INVALID;
    if (hr_bt_pcm_get_status(queue, &status) != HR_BT_PCM_OK)
        return HR_BT_FEED_INVALID;
    if (!status.enabled)
        return HR_BT_FEED_STOPPED;
    if (hr_sbc_frame_info(frame, bytes, &info) != HR_SBC_OK || info.bytes != bytes) {
        hr_sbc_discontinuity(decoder);
        return HR_BT_FEED_BAD_FRAME;
    }
    if (info.sample_rate != status.source_hz)
        return HR_BT_FEED_WRONG_RATE;
    if (info.samples > HR_BT_PCM_CAPACITY - status.queued_frames)
        return HR_BT_FEED_BACKPRESSURE;
    result = hr_sbc_decode(decoder, frame, bytes, scratch);
    if (result != HR_SBC_OK)
        return result == HR_SBC_INVALID ? HR_BT_FEED_INVALID : HR_BT_FEED_DECODE_ERROR;
    if (scratch->sample_rate != status.source_hz || scratch->frames != info.samples ||
        hr_bt_pcm_push(queue, scratch->stereo, scratch->frames) != HR_BT_PCM_OK)
        return HR_BT_FEED_QUEUE_ERROR;
    return HR_BT_FEED_OK;
}
