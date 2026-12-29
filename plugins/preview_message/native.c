// SPDX-License-Identifier: GPL-3.0-or-later
// The eye in the chat bar while something is typed, and with a setting while files wait there. A click hands the text
// and the files to plugin.py, which shows them. The message box and the list of files are only read (draft.h).

#include "native.addr.h"
#include "../../preload/native/draft.h"

#define PMSG_LONGEST 65536
#define PMSG_CHANNEL 0x8       // in ChatPaneView: its channel's id, if the word before is 1

static struct draft_rows pmsg_rows = {NULL, PMSG_READ, PMSG_TYPE, PMSG_EDITOR};

static int pmsg_has_text(const char *text, size_t len) {
    for (size_t i = 0; i < len; i++)
        if (!strchr(" \t\r\n", text[i]) || !text[i]) return 1;
    return 0;
}

// The files waiting in a pane. Phoenix copies its list each time it draws the bar, so what is needed is noted then: only
// numbers, a name and a path, never a file's bytes.
#define PMSG_FILE 0x418
#define PMSG_FILE_ID 0x400
#define PMSG_FILE_NAME 0x1f0   // pointer and length
#define PMSG_FILE_SPOILER 0x3ac
#define PMSG_FILE_KIND 0x3b8   // 1: on disk, 0: in memory (pasted)
#define PMSG_FILE_SOURCE 0x3c0
#define PMSG_MOST 10           // as many as one message takes
#define PMSG_PANE 0x4000       // Phoenix's list of their numbers is a Vec in the pane, near its start
#define PMSG_COPY (10 << 20)   // as LIMIT in core/pictures.py

struct pmsg_file {
    uint64_t id, size;         // the size only of what is in memory
    const uint8_t *source, *bytes;
    char name[256], path[1024];
    int on_disk, spoiler;
};
static struct pmsg_waiting {
    const uint8_t *list;
    size_t n;
    unsigned used;
    struct pmsg_file f[PMSG_MOST];
} pmsg_waiting[4];
static unsigned pmsg_clock;    // 0: nothing was noted yet

static int pmsg_files_on(void) { return native_setting_on("PreviewMessage", "files", 0); }

static int pmsg_string(char *out, size_t cap, const uint8_t *ptr, uint64_t len) {
    out[0] = 0;
    if (!ptr || !len || len >= cap) return 0;
    for (uint64_t at_ = 0, n; at_ < len; at_ += n) {
        n = len - at_ < 256 ? len - at_ : 256;   // mem_read takes up to 512
        if (!mem_read(out + at_, ptr + at_, n)) return out[0] = 0;
    }
    out[len] = 0;
    return strlen(out) == len;
}

static void pmsg_note(struct pmsg_file *f, const uint8_t *file) {
    const uint8_t *name;
    uint64_t len, arc[5];      // strong, weak, capacity, pointer, length
    uint32_t kind;
    memcpy(&f->id, file + PMSG_FILE_ID, 8);
    memcpy(&name, file + PMSG_FILE_NAME, 8);
    memcpy(&len, file + PMSG_FILE_NAME + 8, 8);
    memcpy(&kind, file + PMSG_FILE_KIND, 4);
    memcpy(&f->source, file + PMSG_FILE_SOURCE, 8);
    pmsg_string(f->name, sizeof f->name, name, len);
    f->on_disk = kind == 1, f->spoiler = file[PMSG_FILE_SPOILER] == 1, f->path[0] = 0, f->bytes = NULL, f->size = 0;
    if (kind > 1 || !f->source || !mem_read(arc, f->source, sizeof arc) || !arc[0] || !arc[1] || arc[4] > arc[2]) return;
    if (f->on_disk) pmsg_string(f->path, sizeof f->path, (const uint8_t *)(uintptr_t)arc[3], arc[4]);
    else f->bytes = (const uint8_t *)(uintptr_t)arc[3], f->size = arc[4];
}

typedef void (*pmsg_push_fn)(const uint8_t *list, const uint8_t *file, const uint8_t *end);
static pmsg_push_fn pmsg_push_orig;

static void pmsg_push(const uint8_t *list, const uint8_t *file, const uint8_t *end) {
    uintptr_t here_ = (uintptr_t)&list;
    // its other callers have their list on the stack
    if ((uintptr_t)list - here_ > 1 << 20 && end > file && !((size_t)(end - file) % PMSG_FILE) && pmsg_files_on() &&
        native_on("PreviewMessage")) {
        struct pmsg_waiting *w = &pmsg_waiting[0];
        for (int i = 0; i < 4 && w->list != list; i++)
            if (pmsg_waiting[i].list == list || pmsg_waiting[i].used < w->used) w = &pmsg_waiting[i];
        w->list = list, w->used = ++pmsg_clock, w->n = (size_t)(end - file) / PMSG_FILE;
        for (size_t i = 0; i < w->n && i < PMSG_MOST; i++) pmsg_note(&w->f[i], file + i * PMSG_FILE);
    }
    pmsg_push_orig(list, file, end);
}

// Those still waiting: Phoenix empties the pane's list when the last one is gone, and writes it anew after each change.
static const struct pmsg_waiting *pmsg_files(const uint8_t *pane) {
    if (!pmsg_clock || !pane || !pmsg_files_on()) return NULL;
    for (int i = 0; i < 4; i++) {
        const struct pmsg_waiting *w = &pmsg_waiting[i];
        uint64_t vec[3], id;
        if (!w->list || (uintptr_t)w->list - (uintptr_t)pane >= PMSG_PANE || !mem_read(vec, w->list, sizeof vec)) continue;
        if (!w->n || vec[2] != w->n) continue;
        size_t same = 0;
        while (same < w->n && same < PMSG_MOST && mem_read(&id, (const uint8_t *)(uintptr_t)vec[1] + same * 8, 8) &&
            id == w->f[same].id)
            same++;
        if (same == (w->n < PMSG_MOST ? w->n : PMSG_MOST)) return w;
    }
    return NULL;
}

static int pmsg_fill(struct chat_button *b) {
    size_t len = 0;
    const char *text = cb_bar.app && cb_bar.pane ? draft_text(&pmsg_rows, cb_bar.app, cb_bar.pane, &len) : NULL;
    b->icon = "Eye";
    b->tip = "Preview Message";
    return text && (pmsg_has_text(text, len) || pmsg_files(cb_bar.pane));
}

static size_t pmsg_escape(char *out, const char *text, size_t len) {
    static const char hex[] = "0123456789abcdef";
    size_t n = 0;
    for (size_t i = 0; i < len; i++) {
        uint8_t c = (uint8_t)text[i];
        if ((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9')) out[n++] = (char)c;
        else out[n++] = '%', out[n++] = hex[c >> 4], out[n++] = hex[c & 15];
    }
    return n;
}

// The bytes of a pasted picture, in a file beside the requests; plugin.py takes and deletes it. Its source is still the
// one that was noted, or nothing is written.
static int pmsg_copy(const struct pmsg_file *f) {
    char path[sizeof requests_path + 32];
    uint64_t arc[5];
    const char *slash = strrchr(requests_path, '/');
#if NATIVE_WINDOWS
    const char *back = strrchr(requests_path, '\\');
    if (!slash || (back && back > slash)) slash = back;
#endif
    if (!slash || !f->bytes || !f->size || f->size > PMSG_COPY || !mem_read(arc, f->source, sizeof arc) || !arc[0] ||
        arc[3] != (uintptr_t)f->bytes || arc[4] != f->size)
        return 0;
    snprintf(path, sizeof path, "%.*spreview-%llu", (int)(slash + 1 - requests_path), requests_path, (unsigned long long)f->id);
    FILE *out = fopen(path, "wb");
    if (!out) return 0;
    char part[512];
    int ok = 1;
    for (uint64_t at_ = 0, n; ok && at_ < f->size; at_ += n) {
        n = f->size - at_ < sizeof part ? f->size - at_ : sizeof part;
        ok = mem_read(part, f->bytes + at_, n) && fwrite(part, 1, n, out) == n;
    }
    ok = !fclose(out) && ok;
    if (!ok) remove(path);
    return ok;
}

// "!PreviewMessage<TAB>show <channel> <the text, with %xx for most bytes, or ->", then for each file " <name>:<path>",
// " <name>:=<number>" for a copy or " <name>:", with a ! before the name of a spoiler. In one write: the proxy may read
// the file at any moment.
static int pmsg_ask(uint64_t channel, const char *text, size_t len, const struct pmsg_waiting *w) {
    size_t files = !w ? 0 : w->n < PMSG_MOST ? w->n
                                             : PMSG_MOST;
    char *line = malloc(len * 3 + 80 + files * 3 * (sizeof w->f[0].name + sizeof w->f[0].path + 8));
    if (!line) return 0;
    size_t n = (size_t)snprintf(line, 80, "!PreviewMessage\tshow %llu ", (unsigned long long)channel);
    if (pmsg_has_text(text, len)) n += pmsg_escape(line + n, text, len);
    else line[n++] = '-';
    for (size_t i = 0; i < files; i++) {
        const struct pmsg_file *f = &w->f[i];
        line[n++] = ' ';
        if (f->spoiler) line[n++] = '!';
        n += pmsg_escape(line + n, f->name, strlen(f->name));
        line[n++] = ':';
        if (f->on_disk) n += pmsg_escape(line + n, f->path, strlen(f->path));
        else if (pmsg_copy(f)) n += (size_t)snprintf(line + n, 32, "=%llu", (unsigned long long)f->id);
    }
    line[n++] = '\n', line[n] = 0;
    FILE *f = fopen(requests_path, "ab");
    int ok = f != NULL;
    if (f) {
#if !NATIVE_WINDOWS   // there fputs is always one write
        setvbuf(f, NULL, _IONBF, 0);
#endif
        ok = fputs(line, f) >= 0;
        fclose(f);
    }
    free(line);
    return ok;
}

static void pmsg_click(void *app, const uint8_t *handle) {
    const uint8_t *pane = draft_entity(&pmsg_rows, app, handle, NATIVE_DATA(pmsg_rows.b, PMSG_PANE_TYPE));
    size_t len = 0;
    const char *text = pane ? draft_text(&pmsg_rows, app, pane, &len) : NULL;
    uint64_t channel[2] = {0};
    if (pane) memcpy(channel, pane, sizeof channel);
    const struct pmsg_waiting *files = text ? pmsg_files(pane) : NULL;
    int asked = text && channel[0] == 1 && channel[PMSG_CHANNEL / 8] && len <= PMSG_LONGEST &&
        (files || pmsg_has_text(text, len)) && pmsg_ask(channel[PMSG_CHANNEL / 8], text, len, files);
    LOG("PreviewMessage: %s\n", asked ? "asked for a preview" : "nothing to preview");
}

static void pmsg_install(const struct native_build *b) {
    pmsg_rows.b = b;
    if (cb_add(b, "PreviewMessage", pmsg_fill, pmsg_click, PMSG_WAIT)) {
        LOG("PreviewMessage: no button in the chat bar\n");
        return;
    }
    if (b->fn[PMSG_FILES].addr && b->data[PMSG_FILE_AT].addr && b->data[PMSG_SOURCE_AT].addr)
        pmsg_push_orig = (pmsg_push_fn)native_hook(b, PMSG_FILES, (void *)pmsg_push);
    LOG("PreviewMessage: a button in the chat bar%s\n", pmsg_push_orig ? "" : ", without the waiting files");
}

NATIVE_PLUGIN(preview_message, "PreviewMessage", PMSG_BUILDS, PMSG_NFN, PMSG_NDATA, pmsg_install);
#undef NATIVE_PLUGINS
#define NATIVE_PLUGINS (&preview_message)
