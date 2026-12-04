#include "audio_avdtp.h"

int hr_audio_avdtp_sbc_config(const uint8_t *services, size_t length, uint8_t codec[4])
{
    const uint8_t *selected = 0;

    if (!services || !codec)
        return -1;

    while (length) {
        size_t size;
        if (length < 2)
            return -1;
        size = services[1];
        if (size > length - 2)
            return -1;

        if (services[0] == 7) {
            /* Media Codec, audio media type, SBC, four codec bytes. */
            if (selected || size != 6 || services[2] != 0 || services[3] != 0)
                return -1;
            selected = services + 4;
        }

        services += 2 + size;
        length -= 2 + size;
    }

    if (!selected)
        return -1;

    /* Stage the complete value before writing, including for overlapping input. */
    const uint8_t config[4] = {selected[0], selected[1], selected[2], selected[3]};
    for (size_t i = 0; i < sizeof config; ++i)
        codec[i] = config[i];
    return 0;
}
