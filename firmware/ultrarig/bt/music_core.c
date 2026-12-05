/* The music's decoding on the second core (the firmware with Bluetooth audio).
 *
 * The first core is nearly full with a capture running, and the second has time left that it spent polling: its worker
 * (flash_helpers_second_task, capture_async_worker) runs one job of the capture for each half block and looks for the next
 * in a loop. So the worker decodes the music (firmware/mini_bt_audio/audio_owner.c, hr_audio_owner_turn: one packet taken
 * or one frame decoded a call), in the time between its jobs, and the first core only passes the packets on.
 *
 * - No capture: the worker sleeps on its semaphore. The first core wakes it (hr_audio_decoder_kick, from the owner's
 *   timer work every 2 ms while a stream is on); the worker turns until nothing moves (hr_music_idle), raises its
 *   sleeping flag, turns once more (hr_music_step: a packet that came meanwhile is seen by one of the two) and sleeps.
 * - A capture: the worker polls, and every 1,024 polls that find no job it calls hr_music_poll (the application's own
 *   watch first). The worker stamps the time it takes each job, on two slots in turn (hyperrig_music_times, in
 *   capture_async_worker), and from the last three the time of the next is known, whether they come two a block or
 *   one at even gaps. A step is taken only while the time left until then is more than a step usually takes and a
 *   margin, so that a job is not kept waiting, which the first core would wait for. When no job has come for a
 *   while, one step a call.
 *
 * A flash write halts the other core by hardware (storage_platform_enter), so that this code runs from flash on the
 * second core as the Bluetooth parts do on the first. HyperRig code. */
#define SOUND __attribute__((section(".ram_text")))

struct hr_audio_owner;
extern struct hr_audio_owner hr_audio_owner_probe;
extern int hr_audio_owner_turn(struct hr_audio_owner *owner);
extern unsigned char L01c26890[];                         /* the application's state: +30 the worker sleeps, +3588 its semaphore */
extern int L020403ee(void *semaphore);                    /* posts a semaphore */
extern void ram_callbacks_idle_watch(void);               /* the worker's own watch, every 1,024 idle polls */
extern void storage_coordination_irq_enter(void);         /* this core's interrupts off, counted */
extern void storage_coordination_irq_leave(void);

/* The capture worker writes these as it takes a job: [slot] when, [2 + slot] the time before that, [4] the slot. */
unsigned hyperrig_music_times[5];
/* What the decoding did, for the console (BTAUDIO): steps between jobs, steps with no job flowing, steps of a sleeping
 * worker, a step's usual length in ticks, the times a job was near and the step waited, and how often the worker came
 * to sleep and to its idle call. */
unsigned hyperrig_music_counts[7];

#define NOW() (*(volatile unsigned *)0x10704u)            /* the counter the capture engine times itself with */
enum {
    PERIOD_MOST = 260000,                                 /* a block is 159,700 ticks at 360 MHz and 175,700 at 396 */
    STEP_FIRST = 14000,                                   /* a step before any was timed */
    STEP_MOST = 30000,                                    /* a step that took longer counts as this */
    STEP_LEAST = 8000,                                    /* the estimate does not come down below this while steps wait */
    STEP_MARGIN = 2000,
    IDLE_STEPS = 8                                        /* a sleeping worker looks at its own work again after these */
};
/* A step's usual length: the mean of the last eight or so. A step is allowed when the time left before the next job is
 * that and a quarter more and a margin, so a slow one (a quarter of them are, with their code out of the cache) keeps the
 * job waiting a few thousand ticks at most. While steps wait for want of time the estimate comes down towards its floor,
 * so that one slow step never stops the music for good. */
static unsigned usual;

SOUND static int timed_step(void)
{
    unsigned from, took;
    int did;
    /* With this core's interrupts off, as the worker's own jobs run: a step then takes what it takes (a frame is about
     * 0.17 ms) and is not stretched over a block by what would interrupt it, which the next job would wait for. */
    storage_coordination_irq_enter();
    from = NOW();
    did = hr_audio_owner_turn(&hr_audio_owner_probe);
    took = NOW() - from;
    storage_coordination_irq_leave();
    if (!did)
        return 0;
    if (took > STEP_MOST)
        took = STEP_MOST;
    usual = (unsigned)((int)usual + ((int)took - (int)usual) / 8);
    hyperrig_music_counts[3] = usual;
    return 1;
}

SOUND void hr_music_poll(void)
{
    ram_callbacks_idle_watch();
    ++hyperrig_music_counts[6];
    if (!usual)
        usual = STEP_FIRST;
    for (;;) {
        const unsigned *t = hyperrig_music_times;
        unsigned now = NOW(), slot = t[4] & 1u, last = t[slot];
        unsigned quiet = now - last, gap = last - t[slot ^ 1u], block = last - t[2u + slot];
        int left;
        if (quiet > 2u * PERIOD_MOST || (gap > PERIOD_MOST && block > PERIOD_MOST)) {
            if (timed_step())                             /* no jobs, or far apart: nothing to keep waiting */
                ++hyperrig_music_counts[1];
            return;
        }
        /* When the next job comes. The jobs come two a block, at uneven gaps: the next is a block after the one before
         * the last. When that does not hold (the last and the one two before it are more than a block apart), they
         * come one at even gaps: the next is a gap after the last. */
        left = block <= PERIOD_MOST ? (int)(block - gap - quiet) : (int)(gap - quiet);
        if (left < (int)(usual + (usual >> 2) + STEP_MARGIN)) {
            ++hyperrig_music_counts[4];                   /* a job is due, late, or too near for a step */
            if (left > 0 && usual > STEP_LEAST)
                usual -= (usual - STEP_LEAST + 63u) >> 6;
            return;
        }
        if (!timed_step())
            return;
        ++hyperrig_music_counts[0];
    }
}

/* The worker before it sleeps. Returns 1 when it stopped at its limit, with more to do perhaps. */
int hr_music_idle(void)
{
    ++hyperrig_music_counts[5];
    for (unsigned steps = 0; steps < IDLE_STEPS; ++steps) {
        if (!hr_audio_owner_turn(&hr_audio_owner_probe))
            return 0;
        ++hyperrig_music_counts[2];
    }
    return 1;
}

int hr_music_step(void)
{
    if (!hr_audio_owner_turn(&hr_audio_owner_probe))
        return 0;
    ++hyperrig_music_counts[2];
    return 1;
}

void hr_audio_decoder_kick(void)
{
    if (L01c26890[30])
        (void)L020403ee(L01c26890 + 3588);
}
