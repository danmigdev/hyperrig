/* WebSocket for the service (hrws.h). HyperRig code. */
#include "hrws.h"

#include <stdio.h>
#include <string.h>
#include <strings.h>

static uint32_t rol(uint32_t x, int n)
{
    return x << n | x >> (32 - n);
}

/* SHA-1 (FIPS 180-4). The message is taken with its padding as it goes: the bytes, 0x80, zeros, and the length in bits as 64
 * bits big-endian, to a multiple of 64 bytes. */
void hr_sha1(const uint8_t *data, size_t length, uint8_t out[20])
{
    uint32_t h[5] = { 0x67452301u, 0xEFCDAB89u, 0x98BADCFEu, 0x10325476u, 0xC3D2E1F0u };
    const size_t total = ((length + 8) / 64 + 1) * 64;
    uint8_t block[64];
    size_t at, k;
    for (at = 0; at < total; at += 64) {
        uint32_t w[80], a, b, c, d, e, f, x, t;
        int i;
        for (i = 0; i < 64; ++i) {
            size_t n = at + (size_t)i;
            block[i] = n < length ? data[n] : n == length ? 0x80 : 0;
        }
        if (at + 64 == total)
            for (i = 0; i < 8; ++i)
                block[56 + i] = (uint8_t)((uint64_t)length * 8u >> (56 - 8 * i));
        for (i = 0; i < 16; ++i)
            w[i] = (uint32_t)block[4 * i] << 24 | (uint32_t)block[4 * i + 1] << 16 | (uint32_t)block[4 * i + 2] << 8 | block[4 * i + 3];
        for (i = 16; i < 80; ++i)
            w[i] = rol(w[i - 3] ^ w[i - 8] ^ w[i - 14] ^ w[i - 16], 1);
        a = h[0], b = h[1], c = h[2], d = h[3], e = h[4];
        for (i = 0; i < 80; ++i) {
            if (i < 20)
                f = (b & c) | (~b & d), x = 0x5A827999u;
            else if (i < 40)
                f = b ^ c ^ d, x = 0x6ED9EBA1u;
            else if (i < 60)
                f = (b & c) | (b & d) | (c & d), x = 0x8F1BBCDCu;
            else
                f = b ^ c ^ d, x = 0xCA62C1D6u;
            t = rol(a, 5) + f + e + x + w[i];
            e = d, d = c, c = rol(b, 30), b = a, a = t;
        }
        h[0] += a, h[1] += b, h[2] += c, h[3] += d, h[4] += e;
    }
    for (k = 0; k < 5; ++k) {
        out[4 * k] = (uint8_t)(h[k] >> 24);
        out[4 * k + 1] = (uint8_t)(h[k] >> 16);
        out[4 * k + 2] = (uint8_t)(h[k] >> 8);
        out[4 * k + 3] = (uint8_t)h[k];
    }
}

static void base64(const uint8_t *in, size_t length, char *out)
{
    static const char digits[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    size_t i;
    for (i = 0; i < length; i += 3) {
        uint32_t v = (uint32_t)in[i] << 16 | (i + 1 < length ? (uint32_t)in[i + 1] << 8 : 0) | (i + 2 < length ? in[i + 2] : 0);
        *out++ = digits[v >> 18 & 63];
        *out++ = digits[v >> 12 & 63];
        *out++ = i + 1 < length ? digits[v >> 6 & 63] : '=';
        *out++ = i + 2 < length ? digits[v & 63] : '=';
    }
    *out = 0;
}

/* The value of a header, without the spaces around it, into `to` (room bytes); 0 when the request has the header. */
static int header(const char *request, const char *name, char *to, size_t room)
{
    const char *line = strstr(request, "\r\n");
    size_t n = strlen(name);
    while (line) {
        const char *at = line + 2, *end = strstr(at, "\r\n");
        if (!end)
            end = at + strlen(at);
        if ((size_t)(end - at) > n && !strncasecmp(at, name, n) && at[n] == ':') {
            const char *v = at + n + 1;
            size_t length;
            while (v < end && (*v == ' ' || *v == '\t'))
                ++v;
            length = (size_t)(end - v);
            while (length && (v[length - 1] == ' ' || v[length - 1] == '\t'))
                --length;
            if (length >= room)
                return -1;
            memcpy(to, v, length);
            to[length] = 0;
            return 0;
        }
        line = *end ? end : 0;
    }
    return -1;
}

/* Whether a list of comma-separated words has this one, in any case. */
static int has_word(const char *list, const char *word)
{
    size_t n = strlen(word);
    while (*list) {
        while (*list == ' ' || *list == ',')
            ++list;
        if (!strncasecmp(list, word, n) && (list[n] == 0 || list[n] == ',' || list[n] == ' '))
            return 1;
        while (*list && *list != ',')
            ++list;
    }
    return 0;
}

int hr_ws_handshake(const char *request, const char *path, const char *origins, char answer[512])
{
    static const char guid[] = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11";
    char key[64], value[256], method[8], target[128], version[16], both[64 + sizeof guid];
    uint8_t digest[20];
    char accept[32];
    const char *o;
    int allowed = 0;
    if (sscanf(request, "%7s %127s %15s", method, target, version) != 3 || strcmp(method, "GET") || strcmp(version, "HTTP/1.1")) {
        snprintf(answer, 512, "HTTP/1.1 400 Bad Request\r\nConnection: close\r\nContent-Length: 0\r\n\r\n");
        return -1;
    }
    if (strcmp(target, path)) {
        snprintf(answer, 512, "HTTP/1.1 404 Not Found\r\nConnection: close\r\nContent-Length: 0\r\n\r\n");
        return -1;
    }
    if (header(request, "Origin", value, sizeof value) == 0) {
        for (o = origins; *o; o += strlen(o) + 1) {
            size_t n = strlen(o);
            if (!strcmp(o, value))
                allowed = 1;
            else if (o[n - 1] == ':' && !strncmp(o, value, n) && value[n] && strlen(value + n) <= 5 && strspn(value + n, "0123456789") == strlen(value + n))
                allowed = 1;                            /* an origin that ends with ':' stands for itself with any port */
        }
        if (!allowed) {
            snprintf(answer, 512, "HTTP/1.1 403 Forbidden\r\nConnection: close\r\nContent-Length: 0\r\n\r\n");
            return -1;
        }
    }
    if (header(request, "Upgrade", value, sizeof value) || !has_word(value, "websocket") || header(request, "Connection", value, sizeof value) ||
        !has_word(value, "upgrade") || header(request, "Sec-WebSocket-Version", value, sizeof value) || strcmp(value, "13") ||
        header(request, "Sec-WebSocket-Key", key, sizeof key) || strlen(key) != 24) {
        snprintf(answer, 512, "HTTP/1.1 400 Bad Request\r\nConnection: close\r\nSec-WebSocket-Version: 13\r\nContent-Length: 0\r\n\r\n");
        return -1;
    }
    snprintf(both, sizeof both, "%s%s", key, guid);
    hr_sha1((const uint8_t *)both, strlen(both), digest);
    base64(digest, sizeof digest, accept);
    snprintf(answer, 512, "HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: %s\r\n\r\n", accept);
    return 0;
}

long hr_ws_frame(uint8_t *bytes, size_t have, uint8_t *payload, size_t room, size_t *size, int *opcode)
{
    size_t head = 2, length, i;
    const uint8_t *mask;
    if (have < 2)
        return 0;
    if (bytes[0] & 0x70 || !(bytes[1] & 0x80))         /* a reserved bit, or not masked: no client's frame */
        return -1;
    *opcode = bytes[0] & 15;
    if (*opcode >= 8 && !(bytes[0] & 0x80))             /* a control frame is never in pieces */
        return -1;
    length = bytes[1] & 127;
    if (length == 126) {
        if (have < 4)
            return 0;
        length = (size_t)bytes[2] << 8 | bytes[3];
        head = 4;
    } else if (length == 127) {
        if (have < 10)
            return 0;
        if (bytes[2] | bytes[3] | bytes[4] | bytes[5])
            return -1;
        length = (size_t)bytes[6] << 24 | (size_t)bytes[7] << 16 | (size_t)bytes[8] << 8 | bytes[9];
        head = 10;
    }
    if (length > room || (*opcode >= 8 && length > 125))
        return -1;
    if (have < head + 4 + length)
        return 0;
    mask = bytes + head;
    for (i = 0; i < length; ++i)
        payload[i] = bytes[head + 4 + i] ^ mask[i & 3];
    *size = length;
    return (long)(head + 4 + length);
}

int hr_ws_head(uint8_t head[10], size_t size, int opcode)
{
    head[0] = (uint8_t)(0x80 | (opcode & 15));
    if (size < 126) {
        head[1] = (uint8_t)size;
        return 2;
    }
    if (size < 65536) {
        head[1] = 126;
        head[2] = (uint8_t)(size >> 8);
        head[3] = (uint8_t)size;
        return 4;
    }
    head[1] = 127;
    memset(head + 2, 0, 4);
    head[6] = (uint8_t)(size >> 24);
    head[7] = (uint8_t)(size >> 16);
    head[8] = (uint8_t)(size >> 8);
    head[9] = (uint8_t)size;
    return 10;
}
