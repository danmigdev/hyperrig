#include "LzmaDec.h"

#define PROBABILITIES (1984u + (768u << 4))

/* The decoded image is also the dictionary. Scratch is supplied by the caller. */
int decode_boot_lzma(Byte *output, SizeT size, const Byte *input, SizeT length,
                     CLzmaProb *scratch, SizeT scratch_bytes, const Byte *seed, SizeT seed_size)
{
    CLzmaDec decoder;
    ELzmaStatus status;
    SRes result;
    SizeT consumed = length;
    unsigned i;

    if (scratch_bytes < PROBABILITIES * sizeof(*scratch))
        return -1;
    decoder.prop.lc = 3;
    decoder.prop.lp = 1;
    decoder.prop.pb = 1;
    decoder.prop.dicSize = 1u << 20;
    if (!seed_size || seed_size + size > decoder.prop.dicSize) return -1;
    decoder.seedEnd = seed + seed_size;
    decoder.seedSize = seed_size;
    decoder.probs = scratch;
    decoder.probs_1664 = scratch + 1664;
    decoder.numProbs = PROBABILITIES;
    decoder.dic = output;
    decoder.dicBufSize = size;
    LzmaDec_Init(&decoder);
    result = LzmaDec_DecodeToDic(&decoder, size, input, &consumed, LZMA_FINISH_END, &status);
    for (i = 0; i < PROBABILITIES; ++i)
        scratch[i] = 0;
    return result == SZ_OK && status == LZMA_STATUS_FINISHED_WITH_MARK &&
           consumed == length && decoder.dicPos == size ? 0 : -1;
}
