#include "audio_owner.h"
#include "audio_output_hook.h"

extern struct hr_audio_owner hr_audio_owner_probe;
extern struct hr_audio_handoff hr_audio_handoff_probe;
extern struct hr_audio_output_hook hr_audio_hook_probe;
extern int hr_audio_avdtp_capture_read(const void *endpoint, uint8_t bytes[4]);

extern unsigned char L01c26890[];
extern void ram_callbacks_output_block(void *, unsigned char *, int, unsigned char);

static const void *active_connection;

static int ensure_output_hook(void)
{
    if (!hr_audio_hook_probe.tag) {
        const struct hr_audio_output_binding binding = {
            .context_slot = (void *volatile *)(L01c26890 + 1048 * 4),
            .callback_slot = (hr_audio_output_fn volatile *)(L01c26890 + 1049 * 4),
            .expected_context = 0,
            .expected_callback = ram_callbacks_output_block,
        };
        return hr_audio_output_hook_install(&hr_audio_hook_probe, &hr_audio_handoff_probe, &binding);
    }
    return hr_audio_output_hook_restore(&hr_audio_hook_probe);
}

int hr_audio_avdtp_receiver_start(const void *connection, const void *endpoint)
{
    uint8_t codec[4];
    int result;

    if (!connection || !hr_audio_task_context())
        return HR_AUDIO_OWNER;
    if (active_connection)
        return active_connection == connection ? ensure_output_hook() : HR_AUDIO_BUSY;
    if (hr_audio_avdtp_capture_read(endpoint, codec))
        return HR_AUDIO_INVALID;
    if (!hr_audio_owner_probe.tag) {
        result = hr_audio_owner_init(&hr_audio_owner_probe, &hr_audio_handoff_probe, 30);
        if (result)
            return result;
    }
    result = hr_audio_owner_set_output_guard(&hr_audio_owner_probe, ensure_output_hook);
    if (result)
        return result;
    result = ensure_output_hook();
    if (result)
        return result;
    result = hr_audio_owner_start(&hr_audio_owner_probe, codec);
    if (!result)
        active_connection = connection;
    return result;
}

int hr_audio_avdtp_receiver_stop(const void *connection)
{
    int result;

    if (!active_connection)
        return HR_AUDIO_OK;
    if (active_connection != connection)
        return HR_AUDIO_BUSY;
    result = hr_audio_owner_stop(&hr_audio_owner_probe);
    if (!result)
        active_connection = 0;
    return result;
}



