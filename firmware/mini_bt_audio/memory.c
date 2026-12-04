/* Real freestanding memory/string operations for the isolated audio link. No OS or I/O. */
#include <stddef.h>
#include <stdint.h>

void *memcpy(void *destination, const void *source, size_t length)
{
    unsigned char *out = destination;
    const unsigned char *in = source;
    size_t i;
    for (i = 0; i < length; ++i)
        out[i] = in[i];
    return destination;
}

void *memset(void *destination, int value, size_t length)
{
    unsigned char *out = destination;
    size_t i;
    for (i = 0; i < length; ++i)
        out[i] = (unsigned char)value;
    return destination;
}

int memcmp(const void *left, const void *right, size_t length)
{
    const unsigned char *a = left, *b = right;
    size_t i;
    for (i = 0; i < length; ++i)
        if (a[i] != b[i])
            return (int)a[i] - (int)b[i];
    return 0;
}

int strcmp(const char *left, const char *right)
{
    const unsigned char *a = (const unsigned char *)left;
    const unsigned char *b = (const unsigned char *)right;
    while (*a && *a == *b) {
        ++a;
        ++b;
    }
    return (int)*a - (int)*b;
}

size_t strlen(const char *text)
{
    size_t length = 0;
    while (text[length])
        ++length;
    return length;
}

char *strcpy(char *destination, const char *source)
{
    char *start = destination;
    do {
        *destination++ = *source;
    } while (*source++);
    return start;
}

void *memmove(void *destination, const void *source, size_t length)
{
    unsigned char *out = destination;
    const unsigned char *in = source;
    uintptr_t to = (uintptr_t)destination, from = (uintptr_t)source;
    if (to < from || to - from >= length) {
        size_t i;
        for (i = 0; i < length; ++i)
            out[i] = in[i];
    } else {
        while (length) {
            --length;
            out[length] = in[length];
        }
    }
    return destination;
}
