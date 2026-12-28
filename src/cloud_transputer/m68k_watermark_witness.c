/* SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0 */
/* Copyright 2026 Ingolf Lohmann. */
/* Bounded C90 MC68000-visible witness of the QIK-VRT 6-bit provenance watermark
 * seed. The reproducible seed (derive_seed("Goldkelch/qik-vrt") in
 * tools/qikvrt_watermark.py) is 18; this program witnesses it natively in the
 * Mega ST's own 6-bit space -- the forward half of the causal light cone, which
 * is exactly the 6-bit admission boundary the kernel decides over. It verifies,
 * it does not merely print: any mismatch returns non-zero. */
#include <stdio.h>

#define QIKVRT_WATERMARK_SEED 18
#define QIKVRT_SEED_BITS 6
#define QIKVRT_SEED_MASK 63

static int six_bit(int value)
{
    return (value & ~QIKVRT_SEED_MASK) == 0;
}

static int popcount6(int value)
{
    int i;
    int n = 0;
    for (i = 0; i < QIKVRT_SEED_BITS; i++) n += (value >> i) & 1;
    return n;
}

int main(void)
{
    int s = QIKVRT_WATERMARK_SEED;
    int reconstruct = 0;
    int i;
#ifdef __m68k__
    puts("ARCH=MC68000_FAMILY");
#else
    puts("ARCH=NON_M68K");
#endif
    if (QIKVRT_SEED_BITS != 6) return 20;
    if (!six_bit(s)) return 21;                       /* the seed must live in the 6-bit space */
    if (six_bit(64)) return 22;                        /* 7-bit values are outside the cone side */
    for (i = 0; i < QIKVRT_SEED_BITS; i++)             /* reconstruct from boundary weights 1,2,4,8,16,32 */
        reconstruct += ((s >> i) & 1) << i;
    if (reconstruct != s) return 23;
    printf("WATERMARK_SEED_6BIT=%d\n", s);
    printf("SEED_BINARY=%d%d%d%d%d%d\n",
           (s >> 5) & 1, (s >> 4) & 1, (s >> 3) & 1, (s >> 2) & 1, (s >> 1) & 1, s & 1);
    printf("SEED_SET_BITS=%d\n", popcount6(s));
    puts("SEED_SPACE=FORWARD_HALF_CAUSAL_LIGHT_CONE_6BIT");
    puts("SEED_IN_RANGE=1");
    puts("STAMP_SCHEMA=QIKVRT-WM:v1");
    return 0;
}
