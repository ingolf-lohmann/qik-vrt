/* SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0 */
/* Copyright 2026 Ingolf Lohmann. */
/* Bounded C90 MC68000-visible witness of the QIK-VRT 6-bit provenance watermark
 * seed. It does NOT know the seed: it derives it INDEPENDENTLY from the common
 * origin -- SHA-256 over exactly the preimage that tools/qikvrt_watermark.py
 * uses -- and takes the low 6 bits (the forward half of the causal light cone =
 * the Mega ST's 6-bit admission boundary). Python and this witness derive the
 * same value from the same origin without either hard-coding the other's result.
 * C90-only: 32-bit arithmetic on unsigned long masked to 0xFFFFFFFF. */
#include <stdio.h>
#include <string.h>

#define M32 0xFFFFFFFFUL
#define SEED_BITS 6
#define SEED_MASK 63

/* The shared origin preimage -- byte-identical to _SEED_PREIMAGE in
 * tools/qikvrt_watermark.py with root = the permanent lineage root. */
static const char PREIMAGE[] =
    "QIK-VRT|causal-light-cone|forward-half|quantum-causality-as-IaC"
    "|root=Goldkelch/qik-vrt|seedbits=6|v1";

static unsigned long rotr(unsigned long x, int n)
{
    return ((x >> n) | (x << (32 - n))) & M32;
}

static void sha256(const unsigned char *msg, unsigned long len, unsigned char out[32])
{
    static const unsigned long k[64] = {
        0x428a2f98UL,0x71374491UL,0xb5c0fbcfUL,0xe9b5dba5UL,0x3956c25bUL,0x59f111f1UL,0x923f82a4UL,0xab1c5ed5UL,
        0xd807aa98UL,0x12835b01UL,0x243185beUL,0x550c7dc3UL,0x72be5d74UL,0x80deb1feUL,0x9bdc06a7UL,0xc19bf174UL,
        0xe49b69c1UL,0xefbe4786UL,0x0fc19dc6UL,0x240ca1ccUL,0x2de92c6fUL,0x4a7484aaUL,0x5cb0a9dcUL,0x76f988daUL,
        0x983e5152UL,0xa831c66dUL,0xb00327c8UL,0xbf597fc7UL,0xc6e00bf3UL,0xd5a79147UL,0x06ca6351UL,0x14292967UL,
        0x27b70a85UL,0x2e1b2138UL,0x4d2c6dfcUL,0x53380d13UL,0x650a7354UL,0x766a0abbUL,0x81c2c92eUL,0x92722c85UL,
        0xa2bfe8a1UL,0xa81a664bUL,0xc24b8b70UL,0xc76c51a3UL,0xd192e819UL,0xd6990624UL,0xf40e3585UL,0x106aa070UL,
        0x19a4c116UL,0x1e376c08UL,0x2748774cUL,0x34b0bcb5UL,0x391c0cb3UL,0x4ed8aa4aUL,0x5b9cca4fUL,0x682e6ff3UL,
        0x748f82eeUL,0x78a5636fUL,0x84c87814UL,0x8cc70208UL,0x90befffaUL,0xa4506cebUL,0xbef9a3f7UL,0xc67178f2UL};
    unsigned long h[8];
    unsigned char block[64];
    unsigned long total_bits = len * 8UL;
    unsigned long i;
    unsigned long padded;
    h[0]=0x6a09e667UL; h[1]=0xbb67ae85UL; h[2]=0x3c6ef372UL; h[3]=0xa54ff53aUL;
    h[4]=0x510e527fUL; h[5]=0x9b05688cUL; h[6]=0x1f83d9abUL; h[7]=0x5be0cd19UL;
    /* padded length: message + 0x80 + zeros + 8-byte length, multiple of 64 */
    padded = len + 1;
    while (padded % 64 != 56) padded++;
    padded += 8;
    for (i = 0; i < padded; i += 64) {
        unsigned long w[64];
        unsigned long a,b,c,d,e,f,g,hh;
        int t;
        for (t = 0; t < 64; t++) {
            unsigned long pos = i + (unsigned long)t;
            unsigned char v;
            if (pos < len) v = msg[pos];
            else if (pos == len) v = 0x80;
            else if (pos >= padded - 8) {
                /* 8-byte big-endian bit length. unsigned long may be only 32 bits,
                 * so NEVER shift by >= 32 (that is undefined behaviour in C and
                 * differs per processor -- it gave a wrong seed on MIPS). The
                 * message is bounded, so the top 4 length bytes are zero and the
                 * low 4 come from shifts of 0/8/16/24 only. */
                unsigned long idx = pos - (padded - 8);   /* 0..7, MSB first */
                if (idx < 4) v = 0;
                else {
                    int sh = (int)(7 - idx) * 8;            /* 24,16,8,0 */
                    v = (unsigned char)((total_bits >> sh) & 0xFFUL);
                }
            } else v = 0;
            block[t] = v;
        }
        for (t = 0; t < 16; t++)
            w[t] = ((unsigned long)block[t*4] << 24 | (unsigned long)block[t*4+1] << 16 |
                    (unsigned long)block[t*4+2] << 8 | (unsigned long)block[t*4+3]) & M32;
        for (t = 16; t < 64; t++) {
            unsigned long s0 = rotr(w[t-15],7) ^ rotr(w[t-15],18) ^ (w[t-15] >> 3);
            unsigned long s1 = rotr(w[t-2],17) ^ rotr(w[t-2],19) ^ (w[t-2] >> 10);
            w[t] = (w[t-16] + s0 + w[t-7] + s1) & M32;
        }
        a=h[0];b=h[1];c=h[2];d=h[3];e=h[4];f=h[5];g=h[6];hh=h[7];
        for (t = 0; t < 64; t++) {
            unsigned long S1 = rotr(e,6) ^ rotr(e,11) ^ rotr(e,25);
            unsigned long ch = (e & f) ^ (~e & g);
            unsigned long t1 = (hh + S1 + ch + k[t] + w[t]) & M32;
            unsigned long S0 = rotr(a,2) ^ rotr(a,13) ^ rotr(a,22);
            unsigned long maj = (a & b) ^ (a & c) ^ (b & c);
            unsigned long t2 = (S0 + maj) & M32;
            hh=g; g=f; f=e; e=(d+t1)&M32; d=c; c=b; b=a; a=(t1+t2)&M32;
        }
        h[0]=(h[0]+a)&M32; h[1]=(h[1]+b)&M32; h[2]=(h[2]+c)&M32; h[3]=(h[3]+d)&M32;
        h[4]=(h[4]+e)&M32; h[5]=(h[5]+f)&M32; h[6]=(h[6]+g)&M32; h[7]=(h[7]+hh)&M32;
    }
    for (i = 0; i < 8; i++) {
        out[i*4]   = (unsigned char)((h[i] >> 24) & 0xFFUL);
        out[i*4+1] = (unsigned char)((h[i] >> 16) & 0xFFUL);
        out[i*4+2] = (unsigned char)((h[i] >> 8) & 0xFFUL);
        out[i*4+3] = (unsigned char)(h[i] & 0xFFUL);
    }
}

int main(void)
{
    unsigned char digest[32];
    int seed, i, bits;
#ifdef __m68k__
    puts("ARCH=MC68000_FAMILY");
#else
    puts("ARCH=NON_M68K");
#endif
    sha256((const unsigned char *)PREIMAGE, (unsigned long)strlen(PREIMAGE), digest);
    /* low 6 bits of the 256-bit integer == low 6 bits of the last byte;
       matches Python int(sha256(pre).hexdigest(),16) & 0x3F exactly. */
    seed = digest[31] & SEED_MASK;
    if ((seed & ~SEED_MASK) != 0) return 21;
    bits = 0;
    for (i = 0; i < SEED_BITS; i++) bits += (seed >> i) & 1;
    printf("WATERMARK_SEED_6BIT=%d\n", seed);
    printf("SEED_BINARY=%d%d%d%d%d%d\n",
           (seed>>5)&1,(seed>>4)&1,(seed>>3)&1,(seed>>2)&1,(seed>>1)&1,seed&1);
    printf("SEED_SET_BITS=%d\n", bits);
    puts("SEED_DERIVED_INDEPENDENTLY=sha256_low6_of_shared_preimage");
    puts("SEED_SPACE=FORWARD_HALF_CAUSAL_LIGHT_CONE_6BIT");
    puts("STAMP_SCHEMA=QIKVRT-WM:v1");
    return 0;
}
