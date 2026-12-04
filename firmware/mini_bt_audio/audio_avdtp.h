#ifndef HYPERRIG_AUDIO_AVDTP_H
#define HYPERRIG_AUDIO_AVDTP_H

#include <stddef.h>
#include <stdint.h>

/* Extract the selected four SBC bytes from an AVDTP service configuration.
 * The caller commits them only after the SDK accepts the configuration. */
int hr_audio_avdtp_sbc_config(const uint8_t *services, size_t length, uint8_t codec[4]);

#endif
