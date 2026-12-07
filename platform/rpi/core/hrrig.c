/* See hrrig.h. */
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "hrcab.h"
#include "hrcore.h"
#include "hrlimit.h"
#include "hrrig.h"
#ifdef HR_BASE
#include "hrbase.h"
#endif

#ifndef M_PI
#define M_PI 3.14159265358979323846
#endif

enum { MOST = 128, WORDS = 24, LINE = 1024, FULL = 8388608, LOUDEST = (1 << 27) - 1 };
enum { LEFT, RIGHT, SUM };
enum { EFFECT, CAB, BASE };                             /* BASE: an effect of the pedal's application (hrbase.h) */

struct block {
    int kind, place;
    struct hr_block *effect;
    struct hr_cab *cab;
    struct hr_cut low, high;
    int has_low, has_high;
    float level;
};

struct line {
    int input, mute;
    float trim, level, to_left, to_right;
    unsigned count;
    struct block blocks[HR_RIG_BLOCKS];
};

/* What a preset says: all of a rig that a load replaces. */
struct said {
    unsigned lines;
    struct line line[HR_RIG_LINES];
    struct hr_limiter *limiter;
    float gain;
    unsigned tempo;
    float tuning;
};

struct hr_rig {
    unsigned rate, block;
    struct said now;
    float work[MOST];
    int32_t whole[MOST];
};

static float decibels(double db)
{
    return (float)pow(10.0, db / 20.0);
}

static void plain(struct said *s, unsigned rate)
{
    memset(s, 0, sizeof *s);
    s->lines = 1;
    s->line[0].trim = s->line[0].level = s->line[0].to_left = s->line[0].to_right = 1.0f;
    s->gain = 1.0f;
    s->tempo = 1200;
    s->tuning = 440.0f;
    s->limiter = hr_limiter_new(rate, -1.0, 100.0);
}

static void drop(struct said *s)
{
    unsigned l, b;
    for (l = 0; l < HR_RIG_LINES; ++l)
        for (b = 0; b < s->line[l].count; ++b) {
            hr_block_free(s->line[l].blocks[b].effect);
            hr_cab_free(s->line[l].blocks[b].cab);
        }
    hr_limiter_free(s->limiter);
    memset(s, 0, sizeof *s);
}

struct hr_rig *hr_rig_new(unsigned rate, unsigned block)
{
    struct hr_rig *rig;
    if (rate != HR_RIG_RATE || (block != 32 && block != 64 && block != 128))
        return 0;
    rig = calloc(1, sizeof *rig);
    if (!rig)
        return 0;
    rig->rate = rate;
    rig->block = block;
    plain(&rig->now, rate);
    if (!rig->now.limiter) {
        free(rig);
        return 0;
    }
    return rig;
}

void hr_rig_free(struct hr_rig *rig)
{
    if (!rig)
        return;
    drop(&rig->now);
    free(rig);
}

unsigned hr_rig_block(const struct hr_rig *rig)
{
    return rig->block;
}

unsigned hr_rig_lines(const struct hr_rig *rig)
{
    return rig->now.lines;
}

unsigned hr_rig_delay(const struct hr_rig *rig)
{
    return rig->now.limiter ? hr_limiter_delay(rig->now.limiter) : 0;
}

void hr_rig_run(struct hr_rig *rig, const float *left, const float *right, float *out_left, float *out_right)
{
    const struct said *s = &rig->now;
    unsigned n = rig->block, l, b, i;
    float *x = rig->work;
    memset(out_left, 0, n * sizeof *out_left);
    memset(out_right, 0, n * sizeof *out_right);
    for (l = 0; l < s->lines; ++l) {
        const struct line *line = &s->line[l];
        if (line->mute)
            continue;
        for (i = 0; i < n; ++i)
            x[i] = (line->input == LEFT ? left[i] : line->input == RIGHT ? right[i] : 0.5f * (left[i] + right[i])) * line->trim;
        for (b = 0; b < line->count; ++b) {
            struct block *block = (struct block *)&line->blocks[b];
            if (block->kind == EFFECT || block->kind == BASE) {
                /* the pedal's effects work on whole numbers, 2^23 the full level, and take up to 2^27 */
                for (i = 0; i < n; ++i) {
                    float v = x[i] * (float)FULL;
                    rig->whole[i] = v >= (float)LOUDEST ? LOUDEST : v <= -(float)LOUDEST ? -LOUDEST : (int32_t)lrintf(v);
                }
#ifdef HR_BASE
                if (block->kind == BASE)
                    hr_base_run(block->place, rig->whole, n);
                else
#endif
                    hr_block_run(block->effect, rig->whole, n);
                for (i = 0; i < n; ++i)
                    x[i] = (float)rig->whole[i] / (float)FULL;
            } else {
                hr_cab_run(block->cab, x);
                if (block->has_low)
                    hr_cut_run(&block->low, x, n);
                if (block->has_high)
                    hr_cut_run(&block->high, x, n);
                if (block->level != 1.0f)
                    for (i = 0; i < n; ++i)
                        x[i] *= block->level;
            }
        }
        for (i = 0; i < n; ++i) {
            out_left[i] += x[i] * line->level * line->to_left;
            out_right[i] += x[i] * line->level * line->to_right;
        }
    }
    if (s->gain != 1.0f)
        for (i = 0; i < n; ++i) {
            out_left[i] *= s->gain;
            out_right[i] *= s->gain;
        }
    if (s->limiter)
        hr_limiter_run(s->limiter, out_left, out_right, n);
    hr_core_tick();
#ifdef HR_BASE
    hr_base_tick();
#endif
}

/* The words of a line of the file: split at blanks, a part in double quotes is one word, a # begins a note. */
static unsigned words_of(char *text, char **words)
{
    unsigned count = 0;
    char *p = text;
    while (count < WORDS) {
        while (*p == ' ' || *p == '\t' || *p == '\r' || *p == '\n')
            ++p;
        if (!*p || *p == '#')
            break;
        if (*p == '"') {
            words[count++] = ++p;
            while (*p && *p != '"')
                ++p;
        } else {
            words[count++] = p;
            while (*p && *p != ' ' && *p != '\t' && *p != '\r' && *p != '\n')
                ++p;
        }
        if (!*p)
            break;
        *p++ = 0;
    }
    return count;
}

/* A number, the whole word. */
static int number(const char *word, double *value)
{
    char *end;
    *value = strtod(word, &end);
    return end != word && !*end && isfinite(*value);
}

/* "name=value" among the words from `first` on; 0 when the name is not there, -1 when its value is no number. */
static int option(char **words, unsigned first, unsigned count, const char *name, double *value)
{
    size_t length = strlen(name);
    unsigned k;
    for (k = first; k < count; ++k)
        if (!strncmp(words[k], name, length) && words[k][length] == '=')
            return number(words[k] + length + 1, value) ? 1 : -1;
    return 0;
}

/* Every word from `first` on is one of these names with an = behind it. */
static const char *stranger(char **words, unsigned first, unsigned count, const char *const *names)
{
    unsigned k, j;
    for (k = first; k < count; ++k) {
        const char *equals = strchr(words[k], '=');
        for (j = 0; names[j]; ++j)
            if (equals && strlen(names[j]) == (size_t)(equals - words[k]) && !strncmp(words[k], names[j], strlen(names[j])))
                break;
        if (!names[j])
            return words[k];
    }
    return 0;
}

#define FAULT(...) do { snprintf(error, size, __VA_ARGS__); goto bad; } while (0)

int hr_rig_load(struct hr_rig *rig, const char *path, char *error, unsigned size)
{
    static const char *const CAB_WORDS[] = { "low_cut", "high_cut", "level", "taps", 0 }, *const LIMITER_WORDS[] = { "ceiling", "release", 0 };
    FILE *f = fopen(path, "r");
    struct said s;
    struct line *line = 0;
    char text[LINE], folder[LINE], *words[WORDS];
    int row = 0, begun = 0, output = 0;
#ifdef HR_BASE
    int base_started = 0;
#endif
    double v;
    memset(&s, 0, sizeof s);
    if (size)
        error[0] = 0;
    if (!f) {
        snprintf(error, size, "%s cannot be read", path);
        return -1;
    }
    s.gain = 1.0f;
    s.tempo = 1200;
    s.tuning = 440.0f;
    s.limiter = hr_limiter_new(rig->rate, -1.0, 100.0);
    snprintf(folder, sizeof folder, "%s", path);
    {
        char *slash = strrchr(folder, '/');
        if (slash)
            slash[1] = 0;
        else
            folder[0] = 0;
    }
    while (fgets(text, sizeof text, f)) {
        unsigned count = words_of(text, words);
        ++row;
        if (!count)
            continue;
        if (!begun) {
            if (count != 2 || strcmp(words[0], "hyperrig-rig") || strcmp(words[1], "1"))
                FAULT("line %d: a preset begins with \"hyperrig-rig 1\"", row);
            begun = 1;
        } else if (!strcmp(words[0], "tempo") && count == 2 && number(words[1], &v) && v >= 30.0 && v <= 300.0) {
            s.tempo = (unsigned)lrint(v * 10.0);
        } else if (!strcmp(words[0], "tuning") && count == 2 && number(words[1], &v) && v >= 400.0 && v <= 480.0) {
            s.tuning = (float)v;
        } else if (!strcmp(words[0], "line") && count == 1) {
            if (s.lines == HR_RIG_LINES)
                FAULT("line %d: a rig has %d lines at most", row, HR_RIG_LINES);
            line = &s.line[s.lines++];
            line->input = s.lines == 1 ? LEFT : RIGHT;
            line->trim = line->level = line->to_left = line->to_right = 1.0f;
            output = 0;
        } else if (!strcmp(words[0], "output") && count == 1) {
            output = 1;
            line = 0;
        } else if (output && !strcmp(words[0], "gain") && count == 2 && number(words[1], &v) && v >= -60.0 && v <= 24.0) {
            s.gain = decibels(v);
        } else if (output && !strcmp(words[0], "limiter") && count >= 2 && (!strcmp(words[1], "on") || !strcmp(words[1], "off"))) {
            double ceiling = -1.0, release = 100.0;
            if (stranger(words, 2, count, LIMITER_WORDS))
                FAULT("line %d: the limiter has no \"%s\"", row, stranger(words, 2, count, LIMITER_WORDS));
            if (option(words, 2, count, "ceiling", &ceiling) < 0 || ceiling > 0.0 || ceiling < -24.0)
                FAULT("line %d: the limiter's ceiling is 0 to -24 dB", row);
            if (option(words, 2, count, "release", &release) < 0 || release < 1.0 || release > 2000.0)
                FAULT("line %d: the limiter's release is 1 to 2000 ms", row);
            hr_limiter_free(s.limiter);
            s.limiter = strcmp(words[1], "on") ? 0 : hr_limiter_new(rig->rate, ceiling, release);
            if (!strcmp(words[1], "on") && !s.limiter)
                FAULT("line %d: no memory", row);
        } else if (line && !strcmp(words[0], "input") && count == 2 && (!strcmp(words[1], "left") || !strcmp(words[1], "right") || !strcmp(words[1], "sum"))) {
            line->input = !strcmp(words[1], "left") ? LEFT : !strcmp(words[1], "right") ? RIGHT : SUM;
        } else if (line && !strcmp(words[0], "trim") && count == 2 && number(words[1], &v) && v >= -60.0 && v <= 40.0) {
            line->trim = decibels(v);
        } else if (line && !strcmp(words[0], "level") && count == 2 && number(words[1], &v) && v >= -60.0 && v <= 24.0) {
            line->level = decibels(v);
        } else if (line && !strcmp(words[0], "pan") && count == 2 && number(words[1], &v) && v >= -100.0 && v <= 100.0) {
            /* in the middle the line is in both outputs at its level; towards a side the other output fades out */
            line->to_left = v <= 0.0 ? 1.0f : (float)cos(v / 100.0 * M_PI / 2.0);
            line->to_right = v >= 0.0 ? 1.0f : (float)cos(-v / 100.0 * M_PI / 2.0);
            if (v == 100.0)
                line->to_left = 0.0f;
            if (v == -100.0)
                line->to_right = 0.0f;
        } else if (line && !strcmp(words[0], "mute") && count == 1) {
            line->mute = 1;
        } else if (line && !strcmp(words[0], "effect") && count >= 2) {
            struct block *block;
            int type = hr_effect_type(words[1]);
            unsigned k;
            if (type < 0)
                FAULT("line %d: there is no effect \"%s\"", row, words[1]);
            if (line->count == HR_RIG_BLOCKS)
                FAULT("line %d: a line has %d blocks at most", row, HR_RIG_BLOCKS);
            block = &line->blocks[line->count];
            block->kind = EFFECT;
            block->effect = hr_block_new((unsigned)type);
            if (!block->effect)
                FAULT("line %d: no memory", row);
            ++line->count;
            for (k = 2; k < count; ++k) {
                char *equals = strchr(words[k], '=');
                if (!equals || !number(equals + 1, &v) || v != floor(v) || v < -32768.0 || v > 32767.0)
                    FAULT("line %d: \"%s\" is not parameter=whole number", row, words[k]);
                *equals = 0;
                if (hr_block_set(block->effect, words[k], (int)v))
                    FAULT("line %d: %s has no parameter \"%s\"", row, words[1], words[k]);
            }
        } else if (line && !strcmp(words[0], "base") && count >= 2) {
#ifdef HR_BASE
            /* An effect of the pedal's application. Its memory is the pedal's, of which there is one: a preset that has such
             * effects starts that memory anew, so a rig has them from one load at a time. */
            struct block *block;
            const char *image = getenv("HR_BASE_IMAGE");
            unsigned k;
            int type = hr_base_type(words[1]), place;
            if (type < 0)
                FAULT("line %d: the pedal has no effect \"%s\"", row, words[1]);
            if (line->count == HR_RIG_BLOCKS)
                FAULT("line %d: a line has %d blocks at most", row, HR_RIG_BLOCKS);
            if (!base_started) {
                if (hr_base_start(image ? image : "base-image.bin"))
                    FAULT("line %d: the pedal's memory is not at %s (HR_BASE_IMAGE names the file)", row, image ? image : "base-image.bin");
                base_started = 1;
            }
            place = hr_base_new(type);
            if (place < 0)
                FAULT("line %d: the pedal's application does not make \"%s\" (%d)%s%s", row, words[1], place, hr_base_fault() ? ": " : "", hr_base_fault() ? hr_base_fault() : "");
            block = &line->blocks[line->count++];
            block->kind = BASE;
            block->place = place;
            for (k = 2; k < count; ++k) {
                char *equals = strchr(words[k], '=');
                if (!equals || !number(equals + 1, &v) || v != floor(v) || v < -32768.0 || v > 32767.0)
                    FAULT("line %d: \"%s\" is not parameter=whole number", row, words[k]);
                *equals = 0;
                if (hr_base_set(place, words[k], (int)v))
                    FAULT("line %d: %s has no parameter \"%s\"", row, words[1], words[k]);
            }
#else
            FAULT("line %d: this build has not the pedal's own effects (\"base\")", row);
#endif
        } else if (line && !strcmp(words[0], "cab") && count >= 2) {
            struct block *block;
            char file[2 * LINE];
            double low = 0.0, high = 0.0, level = 0.0, most = 0.0;
            unsigned taps_count;
            float *taps;
            if (line->count == HR_RIG_BLOCKS)
                FAULT("line %d: a line has %d blocks at most", row, HR_RIG_BLOCKS);
            if (stranger(words, 2, count, CAB_WORDS))
                FAULT("line %d: a cab has no \"%s\"", row, stranger(words, 2, count, CAB_WORDS));
            if (option(words, 2, count, "low_cut", &low) < 0 || (low != 0.0 && (low < 10.0 || low > 2000.0)))
                FAULT("line %d: a cab's low cut is 10 to 2000 Hz", row);
            if (option(words, 2, count, "high_cut", &high) < 0 || (high != 0.0 && (high < 1000.0 || high > 20000.0)))
                FAULT("line %d: a cab's high cut is 1000 to 20000 Hz", row);
            if (option(words, 2, count, "level", &level) < 0 || level < -60.0 || level > 24.0)
                FAULT("line %d: a cab's level is -60 to 24 dB", row);
            if (option(words, 2, count, "taps", &most) < 0 || (most != 0.0 && (most < 64.0 || most > HR_CAB_TAPS || most != floor(most))))
                FAULT("line %d: a cab's taps are 64 to %d", row, HR_CAB_TAPS);
            snprintf(file, sizeof file, "%s%s", words[1][0] == '/' ? "" : folder, words[1]);
            taps = hr_cab_file(file, rig->rate, (unsigned)most, &taps_count);
            if (!taps)
                FAULT("line %d: %s is not a WAV file of an impulse response", row, file);
            block = &line->blocks[line->count];
            block->kind = CAB;
            block->cab = hr_cab_new(taps, taps_count, rig->block);
            free(taps);
            if (!block->cab)
                FAULT("line %d: no memory", row);
            ++line->count;
            block->level = decibels(level);
            if ((block->has_low = low != 0.0))
                hr_cut_low(&block->low, low, rig->rate);
            if ((block->has_high = high != 0.0))
                hr_cut_high(&block->high, high, rig->rate);
        } else
            FAULT("line %d: \"%s\" is not understood here", row, words[0]);
    }
    if (!begun)
        FAULT("%s is empty", path);
    if (!s.lines)
        FAULT("%s has no line", path);
    fclose(f);
    drop(&rig->now);
    rig->now = s;
    hr_core_tempo(s.tempo);
    hr_core_tuning(s.tuning);
    return 0;
bad:
    fclose(f);
    drop(&s);
    return -1;
}
