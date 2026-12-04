/* Bluetooth diagnostics use a bounded RAM trace and the resident formatter.
 * A debugger can read the newest bytes at hr_bt_log_written modulo the trace size. */
#include <stdarg.h>
#include <stddef.h>
#include <stdint.h>

extern int L02006902(char *out, unsigned capacity, const char *format, va_list args);
extern void storage_coordination_irq_enter(void);
extern void storage_coordination_irq_leave(void);

#define TRACE_SIZE 1024u
volatile unsigned char hr_bt_log_trace[TRACE_SIZE];
volatile uint32_t hr_bt_log_written;
static volatile uint8_t trace_lock;

static void append(const char *text, unsigned length)
{
    storage_coordination_irq_enter();
    __asm__ volatile("csync\n1: testset b[%0]\nifeq goto 1b\ncsync"
                     :: "r"(&trace_lock) : "memory");
    uint32_t cursor = hr_bt_log_written;
    for (unsigned i = 0; i < length; ++i)
        hr_bt_log_trace[cursor++ & (TRACE_SIZE - 1)] = (unsigned char)text[i];
    __asm__ volatile("csync" ::: "memory");
    hr_bt_log_written = cursor;
    __asm__ volatile("csync" ::: "memory");
    trace_lock = 0;
    storage_coordination_irq_leave();
}

static int emit(const char *format, va_list args)
{
    char line[128];
    int count = L02006902(line, sizeof(line), format, args);
    if (count > 0) {
        unsigned length = (unsigned)count;
        if (length >= sizeof(line))
            length = sizeof(line) - 1;
        append(line, length);
    }
    return count;
}

int printf(const char *format, ...)
{
    va_list args;
    va_start(args, format);
    int count = emit(format, args);
    va_end(args);
    return count;
}

int putchar(int value)
{
    char byte = (char)value;
    append(&byte, 1);
    return (unsigned char)byte;
}

int puts(const char *text)
{
    unsigned length = 0;
    while (length < TRACE_SIZE && text[length] != '\0')
        ++length;
    append(text, length);
    putchar('\n');
    return 0;
}

void log_print(int level, const char *tag, const char *format, ...)
{
    (void)level;
    if (tag != NULL) {
        unsigned length = 0;
        while (length < 32 && tag[length] != '\0')
            ++length;
        append(tag, length);
        append(": ", 2);
    }
    va_list args;
    va_start(args, format);
    emit(format, args);
    va_end(args);
}

void put_buf(const unsigned char *data, int length)
{
    static const char hex[] = "0123456789ABCDEF";
    char line[16 * 3 + 1];
    if (length > (int)TRACE_SIZE)
        length = TRACE_SIZE;
    while (length > 0) {
        int count = length < 16 ? length : 16;
        unsigned written = 0;
        for (int i = 0; i < count; ++i) {
            unsigned byte = *data++;
            line[written++] = hex[byte >> 4];
            line[written++] = hex[byte & 15];
            line[written++] = ' ';
        }
        line[written++] = '\n';
        append(line, written);
        length -= count;
    }
}

void printf_buf(const unsigned char *data, int length)
{
    put_buf(data, length);
}
