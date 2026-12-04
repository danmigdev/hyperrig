#include "audio_avdtp.h"

/* There are two connections, each with a single SBC endpoint in this SDK graph.
 * Calls in this placement experiment are serialized by the btstack task. */
static struct {
    const void *endpoint;
    uint8_t bytes[4];
} configs[2];

void hr_audio_avdtp_capture_reset(void)
{
    for (unsigned i = 0; i < 2; ++i)
        configs[i].endpoint = 0;
}

void hr_audio_avdtp_capture(const void *endpoint, const uint8_t *services, size_t length)
{
    uint8_t bytes[4];
    unsigned slot = 2;

    if (!endpoint || hr_audio_avdtp_sbc_config(services, length, bytes))
        return;
    for (unsigned i = 0; i < 2; ++i) {
        if (configs[i].endpoint == endpoint) {
            slot = i;
            break;
        }
        if (!configs[i].endpoint)
            slot = i;
    }
    if (slot == 2)
        return;

    for (unsigned i = 0; i < sizeof bytes; ++i)
        configs[slot].bytes[i] = bytes[i];
    configs[slot].endpoint = endpoint;
}

int hr_audio_avdtp_capture_read(const void *endpoint, uint8_t bytes[4])
{
    if (!endpoint || !bytes)
        return -1;

    for (unsigned i = 0; i < 2; ++i) {
        if (configs[i].endpoint == endpoint) {
            for (unsigned j = 0; j < sizeof configs[i].bytes; ++j)
                bytes[j] = configs[i].bytes[j];
            return 0;
        }
    }

    return -1;
}

void hr_audio_avdtp_capture_forget(const void *endpoint)
{
    if (!endpoint)
        return;

    for (unsigned i = 0; i < 2; ++i) {
        if (configs[i].endpoint == endpoint)
            configs[i].endpoint = 0;
    }
}
