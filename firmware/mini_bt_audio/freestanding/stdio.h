/* Decoder diagnostics are disabled in this target configuration. This is a
 * declaration, not a printf stub: a live diagnostic call must fail strict link
 * until a real, appropriate output provider is deliberately supplied. */
#ifndef HYPERRIG_SBC_STDIO_H
#define HYPERRIG_SBC_STDIO_H
int printf(const char *format, ...);
#endif
