/* Standard memory-operation declarations for the codec-only freestanding link.
 * memory.c implements copy/fill/move; no placeholder providers are supplied. */
#ifndef HYPERRIG_SBC_STRING_H
#define HYPERRIG_SBC_STRING_H
#include <stddef.h>
void *memcpy(void *destination, const void *source, size_t length);
void *memmove(void *destination, const void *source, size_t length);
void *memset(void *destination, int value, size_t length);
int memcmp(const void *left, const void *right, size_t length);
int strcmp(const char *left, const char *right);
size_t strlen(const char *text);
char *strcpy(char *destination, const char *source);
#endif
