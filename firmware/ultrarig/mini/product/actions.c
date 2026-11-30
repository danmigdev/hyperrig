/* An action of the footswitches' kind, done for HyperRig's own controls: a pair of switches in Custom (pairs.c), and MIDI's map.
 *
 * An action is as in the application's table of the switches (G_ACTIONS): a kind and two bytes. The kinds are the application's:
 *   1 a scene (a: 0 to 7)                 2 a preset (a: 0 to 29), then a scene (b: 0 to 7, or 255 for none)
 *   3 the next preset                     4 the preset before
 *   5 the next scene                      6 the scene before
 *   7 a tap of the tempo                  8 a block on and off (a: its kind, b: which of that kind; or a: its place, b: 255)
 *   9 the tuner on and off               10 the amp on and off
 * and HyperRig's own:
 *  25 the next guitar profile that has a name (profiles.c), for the pairs, the stage view's tiles and MIDI's map
 * The application's own function for them works on a switch's place in its table, with that switch's lights and times; these do
 * the same through the functions that MIDI uses (midi.c), and the editor hears of them as it does of MIDI's.
 * HyperRig code; the names of the application are those of firmware/ultrarig. No hardware test of this code has been made. */
#include <stdint.h>

enum { S_TUNER = 52, S_STEPS = 956, SCENES = 8, PRESETS = 30, NONE_SCENE = 255, EVENT_ENABLE = 101 };
enum { SCENE = 1, PRESET, NEXT, PREVIOUS, NEXT_SCENE, PREVIOUS_SCENE, TAP, BLOCK, TUNER, AMP };
enum { GUITAR = 25 };

extern uint8_t L01c26890[];
extern int preset_storage_available(unsigned preset);
extern int preset_loader_load(unsigned preset);
extern void selection_preset_step(int step);
extern void scene_application_select(unsigned scene);
extern void scene_application_flush(void);
extern void tap_tempo_tap_tempo(uint32_t clock, uint32_t ms);
extern int slot_commands_enable_command(unsigned slot, unsigned on);
extern unsigned slot_commands_requested(void);
extern int preset_band_controls_request_reserve(unsigned on);
extern unsigned preset_application_effect_enabled(unsigned slot);
extern void panel_inputs_event_queue(unsigned kind, unsigned a, unsigned b);
int hyperrig_block_of(unsigned kind, unsigned n);                                    /* ramp.c */
void hyperrig_profile_next(void);                                                    /* profiles.c */
int hyperrig_action(const uint8_t *a, uint32_t clock, uint32_t ms);

/* 1 when it did something. */
int hyperrig_action(const uint8_t *a, uint32_t clock, uint32_t ms)
{
    int slot;
    switch (a[0]) {
    case SCENE:
        if (a[1] >= SCENES)
            return 0;
        scene_application_select(a[1]);
        return 1;
    case PRESET:
        if (a[1] >= PRESETS || !preset_storage_available(a[1]) || preset_loader_load(a[1]))
            return 0;
        if (a[2] < SCENES)
            scene_application_select(a[2]);
        return 1;
    case NEXT:
    case PREVIOUS:
        selection_preset_step(a[0] == NEXT ? 1 : -1);
        return 1;
    case NEXT_SCENE:
    case PREVIOUS_SCENE:
        *(volatile int32_t *)(L01c26890 + S_STEPS) += a[0] == NEXT_SCENE ? 1 : -1;
        scene_application_flush();
        return 1;
    case TAP:
        tap_tempo_tap_tempo(clock, ms);
        return 1;
    case BLOCK:
        if ((slot = hyperrig_block_of(a[1], a[2])) < 0)
            return 0;
        slot_commands_enable_command(slot, !preset_application_effect_enabled(slot));
        panel_inputs_event_queue(EVENT_ENABLE, slot, 0);
        return 1;
    case TUNER:
        L01c26890[S_TUNER] = !L01c26890[S_TUNER];
        return 1;
    case AMP:
        preset_band_controls_request_reserve(!slot_commands_requested());
        return 1;
    case GUITAR:
        hyperrig_profile_next();
        return 1;
    }
    return 0;
}
