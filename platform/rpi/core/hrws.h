/* WebSocket (RFC 6455) as the service needs it: an editor in a web view (the Android app) reaches the pedal's console with it,
 * the same lines as over a plain connection, in frames. Only what a server does: the handshake's answer, a client's frames read,
 * and frames of its own written, unmasked. No state of its own; the program keeps the bytes. HyperRig code. */
#ifndef HYPERRIG_WS_H
#define HYPERRIG_WS_H
#include <stddef.h>
#include <stdint.h>

/* SHA-1 of bytes, as the handshake needs it. */
void hr_sha1(const uint8_t *data, size_t length, uint8_t out[20]);

/* The handshake. `request` is what came before the first empty line (the request line and its headers, with their line
 * ends). 0 when it is a WebSocket request for `path` from an origin of `origins` (a list of whole origins, each ending with
 * a zero, the list with another; one that ends with ':' stands for itself with any port; a request without an origin is
 * taken: it is no page's), and `answer` then holds the server's answer (101); -1 when it is not, and `answer` holds a refusal
 * (400, 403 or 404). `answer` has room for 512 bytes. */
int hr_ws_handshake(const char *request, const char *path, const char *origins, char answer[512]);

/* A client's frame at the start of `bytes`. Returns how many bytes the frame takes when it is all there (and puts its
 * unmasked payload into `payload`, its length into `*size`, its opcode into `*opcode`), 0 when more has to come first, and -1
 * when it is no frame a client may send (not masked, larger than `room`, a reserved bit, a control frame in pieces). */
long hr_ws_frame(uint8_t *bytes, size_t have, uint8_t *payload, size_t room, size_t *size, int *opcode);

/* The head of a server's frame of `size` bytes with `opcode`, final and unmasked: 2, 4 or 10 bytes, how many is returned. */
int hr_ws_head(uint8_t head[10], size_t size, int opcode);

enum { HR_WS_TEXT = 1, HR_WS_BINARY = 2, HR_WS_CLOSE = 8, HR_WS_PING = 9, HR_WS_PONG = 10 };

#endif
