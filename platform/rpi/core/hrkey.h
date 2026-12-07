/* Who may talk to a HyperRig on a Raspberry Pi: a key of 32 bytes that the Pi and one's own editor both have.
 *
 * The service greets a connection with a number that it never used before; the editor answers with a mark that only the key
 * can make of that number (HMAC-SHA-256); the service lets the pedal's lines through after it saw the right mark. The key
 * itself never goes over the network. What this does not do: it hides nothing of what is said afterwards, and it does not
 * stop someone who can change the traffic of one's network. It is for a network that is one's own. */
#ifndef HYPERRIG_RPI_HRKEY_H
#define HYPERRIG_RPI_HRKEY_H
#include <stddef.h>
#include <stdint.h>

enum { HR_KEY_BYTES = 32, HR_KEY_NONCE = 16, HR_KEY_MARK = 32 };

/* The key of a file: 64 hexadecimal digits, and nothing else but an end of line. 0, or -1. */
int hr_key_read(const char *path, uint8_t key[HR_KEY_BYTES]);
/* A number that was not used before, from the system's own source. 0, or -1. */
int hr_key_nonce(uint8_t nonce[HR_KEY_NONCE]);
/* The mark of a nonce under a key. */
void hr_key_mark(const uint8_t key[HR_KEY_BYTES], const uint8_t nonce[HR_KEY_NONCE], uint8_t mark[HR_KEY_MARK]);
/* 1 when the two are the same, in a time that does not say where they differ. */
int hr_key_same(const uint8_t *a, const uint8_t *b, size_t count);
/* Bytes as hexadecimal digits (count * 2 and an end), and back: the bytes that count * 2 digits are, or -1. */
void hr_key_hex(const uint8_t *bytes, size_t count, char *text);
int hr_key_unhex(const char *text, uint8_t *bytes, size_t count);

/* SHA-256 of a piece of memory, and HMAC-SHA-256: for the above, and for a check of them. */
void hr_sha256(const uint8_t *data, size_t count, uint8_t sum[32]);
void hr_hmac_sha256(const uint8_t *key, size_t key_count, const uint8_t *data, size_t count, uint8_t mark[32]);
#endif
