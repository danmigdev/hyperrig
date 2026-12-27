/* Private to hr_service.c. Each trigger belongs to just one instrument, preset and optional scene. Recalls
 * only set live controls. They never save the receiving preset or fire its own links.
 *
 * HRPI slots L              saved presets on line L (1 or 2), as for HRPI voices
 * HRPI target L P           saved preset P, without loading it: active, scenes, ordered effect types, scene names
 * HRPI actions L P          nine bits: a link on preset P, then links on its eight scenes
 * HRPI action L P S         read a link, append '-' to delete it or 'T U H [I:TYPE:R:V ...]' to replace it
 *                           S and U are scene numbers, -1 for no scene. T is the other line's preset.
 *                           H=1 requires T to be playing already. I is a zero-based place including AMP blocks.
 *                           R=-1 for on/off, otherwise the FXT row. V is in that knob's units.
 * HRPI recent L             the last link to L and the changes still in effect
 * HRPI clear L, keep L      restore or adopt these changes without saving
 * HRPI protect L 0|1        the editor reports unsaved edits that a recall would discard
 */
enum { CHANGES = 8, MAX_PLACE = COPIES_MOST * 17 - 1 };
struct change {
    int place, row, value;
    char type[24];
};
struct action {
    int set, target, scene, stay, count;
    struct change op[CHANGES];
};
static struct action actions[LANES][PRESETS][SCENES + 1];
static int action_count;

static void action_forget(int k, int preset, int scene)
{
    struct action *a = &actions[k][preset][scene + 1];
    if (a->set) {
        a->set = 0;
        --action_count;
    }
}

static struct action action_get(int k, int preset, int scene)
{
    struct action a = actions[k][preset][scene + 1];
    if (!a.set && !k && links[preset][scene + 1] >= 0)
        a = (struct action){ .set = 1, .target = links[preset][scene + 1], .scene = -1 };
    return a;
}

static void action_set(int k, int preset, int scene, const struct action *a)
{
    action_forget(k, preset, scene);
    if (!k) {
        /* Leave plain guitar-to-voice recalls readable by older editors. */
        if (a->set && a->scene == -1 && !a->stay && !a->count && !link_set(preset, scene, a->target))
            return;
        link_set(preset, scene, -1);
    }
    if (a->set) {
        actions[k][preset][scene + 1] = *a;
        ++action_count;
    }
}

static int action_key(char **rest, int *k, int *p, int *s)
{
    if (number_of(strtok_r(NULL, " ", rest), 1, LANES, k) ||
        (p && number_of(strtok_r(NULL, " ", rest), 0, PRESETS - 1, p)) ||
        (s && number_of(strtok_r(NULL, " ", rest), -1, SCENES - 1, s)))
        return -1;
    --*k;
    return 0;
}

/* The file and the wire share the grammar. Never store or evaluate arbitrary console text. */
static int action_parse(struct action *a, char *target, char **rest)
{
    char *item;
    memset(a, 0, sizeof *a);
    if (!strcmp(target, "-"))
        return strtok_r(NULL, " ", rest) ? -1 : 0;
    if (number_of(target, 0, PRESETS - 1, &a->target) ||
        number_of(strtok_r(NULL, " ", rest), -1, SCENES - 1, &a->scene) ||
        number_of(strtok_r(NULL, " ", rest), 0, 1, &a->stay))
        return -1;
    while ((item = strtok_r(NULL, " ", rest))) {
        char *type = strchr(item, ':'), *row = type ? strchr(type + 1, ':') : NULL, *value = row ? strchr(row + 1, ':') : NULL;
        if (!value || a->count >= CHANGES)
            return -1;
        *type++ = 0;
        *row++ = 0;
        *value++ = 0;
        struct change *op = a->op + a->count;
        if (number_of(item, 0, MAX_PLACE, &op->place) || number_of(row, -1, KNOB_ROWS - 1, &op->row) ||
            number_of(value, -32768, 32767, &op->value) || (op->row < 0 && (op->value < 0 || op->value > 1)) ||
            !*type || strlen(type) >= sizeof op->type || strspn(type, "abcdefghijklmnopqrstuvwxyz0123456789_") != strlen(type))
            return -1;
        for (int i = 0; i < a->count; ++i)
            if (a->op[i].place == op->place && a->op[i].row == op->row)
                return -1;
        strcpy(op->type, type);
        ++a->count;
    }
    a->set = 1;
    return a->stay && a->scene == -1 && !a->count ? -1 : 0;
}

/* A change takes at most 39 bytes with its space. ACTION_ROOM fits the header and eight changes. */
static void changes_text(char *to, size_t room, const struct change *ops, int count)
{
    for (int i = 0; i < count; ++i) {
        size_t used = strlen(to);
        snprintf(to + used, room - used, " %d:%s:%d:%d", ops[i].place, ops[i].type, ops[i].row, ops[i].value);
    }
}

static void action_text(char *to, size_t room, int k, int p, int s, const struct action *a)
{
    if (!a->set)
        snprintf(to, room, "%d %d %d -", k + 1, p, s);
    else {
        snprintf(to, room, "%d %d %d %d %d %d", k + 1, p, s, a->target, a->scene, a->stay);
        changes_text(to, room, a->op, a->count);
    }
}

static void action_read(char *value)
{
    int k, p, s;
    char *target;
    struct action a;
    if (!action_key(&value, &k, &p, &s) && (target = strtok_r(NULL, " ", &value)) && !action_parse(&a, target, &value))
        action_set(k, p, s, &a);
}

static void action_settings(char *to, size_t room)
{
    size_t at = strlen(to);
    for (int k = 0; k < LANES; ++k)
        for (int p = 0; p < PRESETS; ++p)
            for (int s = -1; s < SCENES; ++s) {
                const struct action *a = &actions[k][p][s + 1];
                if (a->set && room - at >= ACTION_ROOM) {
                    char row[ACTION_ROOM];
                    action_text(row, sizeof row, k, p, s, a);
                    at += (size_t)snprintf(to + at, room - at, "action1=%s\n", row);
                }
            }
}

struct selection { int preset, scene; };
static int selected(int k, struct selection *sel)
{
    struct heard h;
    lane_ask(k, "LVL", &h);
    const char *p = strstr(h.text, " p="), *s = strstr(h.text, " s=");
    if (!p || !s)
        return -1;
    sel->preset = atoi(p + 3);
    sel->scene = atoi(s + 3);
    return 0;
}

/* The fixed part of a preset contains its ordered blocks and the scene mask, even in versions 6 and 7
 * (firmware/ultrarig/mini/product/scenes.c). Only the tail moves in those versions. PREC reads the record
 * without replacing the sound currently in use. No access to a pedal's files or raw addresses is needed. */
struct destination {
    struct walk w;
    int present[COPIES_MOST];
    unsigned scenes;
    char names[SCENES][16];
};

static int inspect_copy(int k, int c, int preset, struct destination *d)
{
    enum { HEAD = 40, LIMIT = 1880, FIRST = 12, EFFECT = 18, TAIL = 1340 };
    struct heard h;
    uint8_t bytes[HEAD + LIMIT], *payload = bytes + HEAD;
    char cmd[24], *rest, *line;
    unsigned sum;
    int length, slot;
    size_t used = 0;
    snprintf(cmd, sizeof cmd, "PREC %d", preset);
    copy_ask(k, c, cmd, &h);
    if (sscanf(h.text, "PREC %d %d %x", &slot, &length, &sum) != 3 || slot != preset || length < 0 || length > LIMIT)
        return -1;
    if (!length)
        return c ? 0 : -1;
    for (line = strtok_r(h.text, "\r\n", &rest); line; line = strtok_r(NULL, "\r\n", &rest)) {
        const char *hex = strchr(line, '+');
        if (hex) {
            size_t n = strlen(++hex);
            if ((n & 1u) || n / 2 > sizeof bytes - used || hr_key_unhex(hex, bytes + used, n / 2))
                return -1;
            used += n / 2;
        }
    }
    if (used != HEAD + (size_t)length || length < FIRST || hr_nam_crc(payload, (uint32_t)length) != sum ||
        payload[0] < 5 || payload[0] > 7 || payload[1] > 16)
        return -1;
    int n = payload[1], packed = payload[0] >= 6, tail = packed ? FIRST + n * EFFECT : TAIL;
    if (length < tail + (packed ? 215 : 84))
        return -1;
    struct walk *w = &d->w;
    d->present[c] = 1;
    if (!c) {
        d->scenes = payload[7];
        for (int i = 0; i < (packed ? 8 : 4); ++i) {
            const uint8_t *name = payload + tail + (i < 4 ? 20 + i * 16 : 151 + (i - 4) * 16);
            for (int j = 0; j < 15 && name[j]; ++j)
                d->names[i][j] = name[j] == ';' ? ',' : name[j] < 32 || name[j] > 126 ? '?' : (char)name[j];
        }
    } else
        d->scenes &= payload[7];
    w->amps[c] = !payload[tail + 6];
    w->count[c] = n;
    for (int j = 0; j < n; ++j) {
        const uint8_t *block = payload + FIRST + EFFECT * j;
        if (block[0] > 1 || block[1] >= TYPES_MOST || !type_name[block[1]][0])
            return -1;
        strcpy(w->name[c][j], type_name[block[1]]);
        w->bank[c][j] = block[0] ? 'Q' : 'P';
        for (int r = 0; r < KNOB_ROWS; ++r)
            w->rows[c][j][r] = (int16_t)(block[4 + 2 * r] | block[5 + 2 * r] << 8);
    }
    return 0;
}

static int inspect_target(int k, int preset, struct destination *d)
{
    memset(d, 0, sizeof *d);
    describe_types();
    for (int c = 0; c < lanes[k].copies; ++c)
        if (inspect_copy(k, c, preset, d))
            return -1;
    walk_order(k, &d->w);
    return 0;
}

static const char *block_type(const struct walk *w, int place)
{
    const int c = w->at[place].c, j = w->at[place].j;
    return j < 0 ? "amp" : w->name[c][j];
}

static int compatible(const struct walk *w, const struct change *op)
{
    if (op->place >= w->n || strcmp(op->type, block_type(w, op->place)))
        return 0;
    if (op->row < 0)
        return 1;
    if (!strcmp(op->type, "amp"))
        return op->row >= 1 && op->row <= 6 && op->value >= (op->row == 1 ? -240 : -120) && op->value <= 120;
    const struct range *range = &knob_range[type_number(op->type, strlen(op->type))][op->row];
    return range->valid && op->value >= range->low && op->value <= range->high;
}

static int matches(const struct walk *w, const struct action *a)
{
    for (int i = 0; i < a->count; ++i)
        if (!compatible(w, a->op + i))
            return 0;
    return 1;
}

static int target_text(int k, int preset, char *to, size_t room)
{
    static struct destination d;
    struct selection sel;
    char mask[SCENES + 1] = "";
    if (inspect_target(k, preset, &d) || selected(k, &sel))
        return -1;
    for (int i = 0; i < SCENES; ++i)
        mask[i] = '0' + ((d.scenes >> i) & 1);
    size_t at = (size_t)snprintf(to, room, "HRPI target %d %d active=%d scenes=%s b=%s", k + 1, preset, preset == sel.preset, mask, d.w.n ? "" : "-");
    for (int i = 0; i < d.w.n; ++i) {
        const char *type = block_type(&d.w, i);
        if (at + strlen(type) + 3 >= room)
            break;                                      /* the editor may address the prefix that fits */
        at += (size_t)snprintf(to + at, room - at, "%s%s", i ? "," : "", type);
    }
    int names = 0;
    for (int i = 0; i < SCENES; ++i)
        if ((d.scenes >> i & 1) && d.names[i][0] && at + 22 < room)
            at += (size_t)snprintf(to + at, room - at, "%s%d:%s", names++ ? ";" : " n=", i, d.names[i]);
    snprintf(to + at, room - at, "\n");
    return 0;
}

/* A change is tied to both its address on the page and the block it resolved to. Restore only a value
 * still equal to what the link wrote. A later manual or MIDI change takes priority. */
struct override {
    unsigned long seq;
    const char *status;
    int from, trigger, target, scene, loaded;
    int count, before[CHANGES], copy[CHANGES], id[CHANGES];
    struct change op[CHANGES];
    struct selection at;
};
static struct override recent[LANES];

static int amp_value(const char *text, int row, int *out)
{
    static const char *const fields[] = { "", " volume=", " bass=", " mid=", " treble=", " presence=", " drive=" };
    const char *value = strstr(text, fields[row]);
    if (!value && row == 6)
        value = strstr(text, " gain=");
    if (!value)
        return -1;
    *out = atoi(strchr(value, '=') + 1);
    return 0;
}

static int knob_value(int k, const struct walk *w, const struct change *op, int *out)
{
    const int c = w->at[op->place].c, j = w->at[op->place].j;
    if (op->row < 0)
        *out = j < 0 ? w->amp_on[c] : w->on[c][j];
    else if (j >= 0)
        *out = w->rows[c][j][op->row];
    else {
        struct heard h;
        copy_ask(k, c, "AMPEQ", &h);
        return amp_value(h.text, op->row, out);
    }
    return 0;
}

static int change_value(int k, int c, int id, int row, int value, int *applied)
{
    struct heard h;
    char cmd[64];
    const char *expected;
    if (id < 0 && row < 0) {
        snprintf(cmd, sizeof cmd, "AMP %d", value);
        expected = "AMP ";
    } else if (id < 0) {
        snprintf(cmd, sizeof cmd, "AMPEQ %d %d", row - 1, value);
        expected = "AMPEQ ";
    } else if (row < 0) {
        snprintf(cmd, sizeof cmd, "FXE %d %d", id, value);
        expected = "FXE ok";
    } else {
        snprintf(cmd, sizeof cmd, "FXP %d %d %d", id, row, value);
        expected = "FXP ok";
    }
    copy_ask(k, c, cmd, &h);
    if (strncmp(h.text, expected, strlen(expected)))
        return -1;
    /* A control may round to its own steps, e.g. AMP drive is in 0.5 dB steps. Clear must compare
     * with what the application actually set, so a rounded value doesn't look like a manual edit. */
    if (applied && row >= 0) {
        if (id < 0)
            return amp_value(h.text, row, applied);
        return sscanf(h.text, "FXP ok %d", applied) == 1 ? 0 : -1;
    }
    return 0;
}

static int clear_changes(int k)
{
    struct override *r = recent + k;
    struct selection now;
    static struct walk w;
    if (!r->count)
        return 0;
    if (selected(k, &now))
        return -1;
    if (now.preset != r->at.preset || now.scene != r->at.scene) {
        r->count = 0;
        return 0;
    }
    chain_walk(k, &w);
    for (int i = r->count - 1; i >= 0; --i) {
        const struct change *op = r->op + i;
        if (!compatible(&w, op))
            return -1;
        const int c = w.at[op->place].c, j = w.at[op->place].j;
        int value;
        if (c != r->copy[i] || (j < 0 ? -1 : w.id[c][j]) != r->id[i] || knob_value(k, &w, op, &value))
            return -1;
        if (value == op->value && change_value(k, c, r->id[i], op->row, r->before[i], NULL))
            return -1;
        --r->count;
    }
    return 0;
}

static int apply_changes(int k, const struct action *a)
{
    struct override *r = recent + k;
    static struct walk w;
    if (!a->count)
        return 0;
    chain_walk(k, &w);
    if (!matches(&w, a) || selected(k, &r->at) || r->at.preset != a->target)
        return -1;
    for (int i = 0; i < a->count; ++i) {
        const struct change *op = a->op + i;
        const int c = w.at[op->place].c, j = w.at[op->place].j;
        r->copy[i] = c;
        r->id[i] = j < 0 ? -1 : w.id[c][j];
        r->op[i] = *op;
        if (knob_value(k, &w, op, &r->before[i]))
            return -1;
    }
    for (int i = 0; i < a->count; ++i) {
        if (change_value(k, r->copy[i], r->id[i], r->op[i].row, r->op[i].value, &r->op[i].value)) {
            clear_changes(k);
            return -1;
        }
        ++r->count;
    }
    return 0;
}

/* Validate all destinations before changing what plays. Like the editor, clear surplus copies when the
 * requested preset is shorter. A command fired here never passes the direct-selection hook. */
static const char *run_action(int k, struct selection now, const struct action *a)
{
    static struct destination d;
    struct heard h;
    char cmd[24];
    int load = now.preset != a->target;
    int scene = a->scene >= 0 && (load || now.scene != a->scene);
    if (a->stay && load)
        return "inactive";
    if ((load || scene) && protected_edits[k])
        return "dirty";
    if (inspect_target(k, a->target, &d) || (a->scene >= 0 && !(d.scenes >> a->scene & 1)))
        return "missing";
    if (!matches(&d.w, a))
        return "changed";
    if (!load && a->count) {
        chain_walk(k, &d.w);
        if (!matches(&d.w, a))
            return "changed";
    }
    if (clear_changes(k))
        return "changed";
    if (load) {
        snprintf(cmd, sizeof cmd, "PLOAD %d", a->target);
        for (int c = 0; c < lanes[k].copies; ++c) {
            if (!d.present[c]) {
                copy_ask(k, c, "PNEW", &h);
                copy_ask(k, c, "AMPX 0", &h);
            } else {
                copy_ask(k, c, cmd, &h);
                if (!strstr(h.text, "PLOAD ok"))
                    return "failed";
                recent[k].loaded = 1;
            }
        }
        lmidi[k].due = 0;
    }
    if (scene) {
        snprintf(cmd, sizeof cmd, "SNAP %d", a->scene);
        for (int c = 0; c < lanes[k].copies; ++c)
            if (d.present[c]) {
                copy_ask(k, c, cmd, &h);
                if (!strstr(h.text, "SNAP ok"))
                    return "failed";
            }
    }
    return apply_changes(k, a) ? "failed" : "ok";
}

static void recent_text(int k, char *answer, size_t room)
{
    const struct override *r = recent + k;
    snprintf(answer, room, "HRPI recent %d seq=%lu status=%s from=%d.%d p=%d s=%d loaded=%d count=%d",
             k + 1, r->seq, r->status ? r->status : "none", r->from, r->trigger,
             r->count ? r->at.preset : r->target, r->count ? r->at.scene : r->scene, r->loaded, r->count);
    changes_text(answer, room, r->op, r->count);
    strcat(answer, "\n");
}

static int action_command(const char *word, char *answer, size_t room)
{
    int k, p, s;
    char *rest;
    int slots = !strcmp(word, "slots"), target = !strcmp(word, "target"), list = !strcmp(word, "actions"), edit = !strcmp(word, "action");
    int clear = !strcmp(word, "clear"), keep = !strcmp(word, "keep"), protect = !strcmp(word, "protect");
    if (!slots && !target && !list && !edit && !clear && !keep && !protect && strcmp(word, "recent"))
        return 0;
    rest = strtok(NULL, "");
    if (!rest || action_key(&rest, &k, target || list || edit ? &p : NULL, edit ? &s : NULL))
        goto invalid;
    if (protect) {
        int flag;
        if (number_of(strtok_r(NULL, " ", &rest), 0, 1, &flag) || strtok_r(NULL, " ", &rest))
            goto invalid;
        protected_edits[k] = flag;
        snprintf(answer, room, "HRPI protect %d %d\n", k + 1, flag);
        return 1;
    }
    if (!edit && strtok_r(NULL, " ", &rest))
        goto invalid;
    if (slots || target) {
        if (k >= lanes_on || !lanes[k].started)
            goto invalid;
        if (slots) {
            char names[860];
            slots_text(k, names, sizeof names);
            snprintf(answer, room, "HRPI slots %d %s\n", k + 1, names);
        } else if (target_text(k, p, answer, room))
            snprintf(answer, room, "HRPI ERR preset missing or unreadable\n");
    } else if (list) {
        char bits[SCENES + 2] = "";
        for (s = -1; s < SCENES; ++s)
            bits[s + 1] = '0' + action_get(k, p, s).set;
        snprintf(answer, room, "HRPI actions %d %d %s\n", k + 1, p, bits);
    } else if (edit) {
        char *to = strtok_r(NULL, " ", &rest), text[ACTION_ROOM];
        struct action a;
        if (to) {
            if (action_parse(&a, to, &rest))
                goto invalid;
            if (a.set) {
                static struct destination d;
                if (!both_active() || inspect_target(1 - k, a.target, &d) ||
                    (a.scene >= 0 && !(d.scenes >> a.scene & 1)) || !matches(&d.w, &a))
                    goto invalid;
            }
            action_set(k, p, s, &a);
            keep_wanted = 1;
        }
        a = action_get(k, p, s);
        action_text(text, sizeof text, k, p, s, &a);
        snprintf(answer, room, "HRPI action %s\n", text);
    } else {
        struct override *r = recent + k;
        if ((clear || keep) && r->count) {
            r->status = clear && clear_changes(k) ? "changed" : clear ? "cleared" : "kept";
            if (keep)
                r->count = 0;
            r->loaded = 0;
            ++r->seq;
        }
        recent_text(k, answer, room);
    }
    return 1;
invalid:
    snprintf(answer, room, "HRPI ERR invalid %s or unavailable destination\n", word);
    return 1;
}

/* Direct editor selections can repeat the active slot. MIDI goes through the application's own control
 * turn and is detected by reading both selections before firing either link. Administrative writes and
 * the editor's individual @N scene changes during a chain rearrangement only refresh the baseline. */
enum { SYNC_ONLY = -1, DIRECT_PRESET = 1, DIRECT_SCENE = 2 };
static int direct[LANES];

static int editing_command(int k, int c, int whole, const char *text, void (*send_to)(const uint8_t *, unsigned, void *), void *to)
{
    int save = !strncmp(text, "PSAVE ", 6) || !strncmp(text, "SNAPSAVE ", 9);
    int load = !strncmp(text, "PLOAD ", 6), scene = !strncmp(text, "SNAP ", 5);
    if (save && recent[k].count) {
        const char *msg = text[0] == 'P' ? "ERR PSAVE keep or clear the linked changes first\n" : "ERR SNAPSAVE keep or clear the linked changes first\n";
        send_to((const uint8_t *)msg, (unsigned)strlen(msg), to);
        return 1;
    }
    if (c > 0 || (!save && !load && !scene && strcmp(text, "PNEW") && strncmp(text, "PDEL ", 5) && strncmp(text, "SNAPDEL ", 8)))
        return 0;
    struct heard h;
    h.n = 0;
    h.text[0] = 0;
    hr_pedal_line(text, heard_into, &h);
    send_to((const uint8_t *)h.text, (unsigned)h.n, to);
    if (strstr(h.text, " ok")) {
        direct[k] = whole && load ? DIRECT_PRESET : whole && scene ? DIRECT_SCENE : SYNC_ONLY;
        if ((load || scene || !strcmp(text, "PNEW")) && recent[k].count) {
            recent[k].count = recent[k].loaded = 0;
            recent[k].status = "cleared";
            ++recent[k].seq;
        }
    }
    return 1;
}

static void voice_turn(void)
{
    static struct selection seen[LANES];
    static int watching;
    static long long due;
    struct selection now[LANES];
    int events[LANES] = { 0 };
    if (!both_active()) {
        if (watching) {
            for (int k = 0; k < LANES; ++k)
                if (recent[k].count) {
                    recent[k].status = clear_changes(k) ? "changed" : "cleared";
                    recent[k].loaded = 0;
                    ++recent[k].seq;
                }
        }
        watching = direct[0] = direct[1] = 0;
        return;
    }
    if (watching && !direct[0] && !direct[1] && now_ns() < due)
        return;
    if (!action_count && !links_count() && !recent[0].count && !recent[1].count) {
        watching = direct[0] = direct[1] = 0;
        return;
    }
    due = now_ns() + 30000000LL;
    if (selected(0, now) || selected(1, now + 1))
        return;
    for (int k = 0; k < LANES; ++k) {
        if (direct[k])
            events[k] = direct[k] > 0 ? direct[k] : 0;
        else if (watching) {
            if (now[k].preset != seen[k].preset)
                events[k] = DIRECT_PRESET;
            else if (now[k].scene != seen[k].scene && now[k].scene >= 0)
                events[k] = DIRECT_SCENE;
        }
        if (recent[k].count && (recent[k].at.preset != now[k].preset || recent[k].at.scene != now[k].scene)) {
            recent[k].count = recent[k].loaded = 0;
            recent[k].status = "cleared";
            ++recent[k].seq;
        }
        seen[k] = now[k];
        direct[k] = 0;
    }
    watching = 1;
    if (!!events[0] == !!events[1])                     /* no change, or both lines directly selected together */
        return;
    int src = events[0] ? 0 : 1, dst = 1 - src;
    int p = now[src].preset, s = events[src] == DIRECT_PRESET ? -1 : now[src].scene;
    if (p < 0 || p >= PRESETS || s < -1 || s >= SCENES)
        return;
    struct action a = action_get(src, p, s);
    if (!a.set)
        return;
    struct override *r = recent + dst;
    ++r->seq;
    r->from = p;
    r->trigger = s;
    r->target = a.target;
    r->scene = a.scene;
    r->loaded = 0;
    doing = "linked recall";
    r->status = run_action(dst, now[dst], &a);
    if (selected(dst, &seen[dst]))                      /* never follow the link back, including a partial load */
        watching = 0;
    doing = "";
}
