/* Freestanding declarations for the pinned decoder's unused hosted include.
 * Allocation is caller-supplied; no heap service is implemented by this header.
 * Any newly used hosted function must acquire a real provider at strict link. */
#ifndef HYPERRIG_SBC_STDLIB_H
#define HYPERRIG_SBC_STDLIB_H
#include <stddef.h>
void *malloc(size_t size);
void *calloc(size_t count, size_t size);
void *realloc(void *memory, size_t size);
void free(void *memory);
int abs(int value);
long labs(long value);
void abort(void);
#endif
