/* SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0 */
/* Copyright 2026 Ingolf Lohmann. */
/* Freestanding WebAssembly witness of the QIK-VRT 6-bit provenance seed.
 * No libc: exports qikvrt_seed() which derives the seed INDEPENDENTLY -- SHA-256
 * over exactly the shared origin preimage (as tools/qikvrt_watermark.py and the
 * native m68k witness), low 6 bits. Built with:
 *   clang --target=wasm32 -nostdlib -Wl,--no-entry -Wl,--export-all -O2
 * Same source of truth, now running inside any browser via the extension. */

typedef unsigned long u32;      /* 32 bits on wasm32 */
#define M32 0xFFFFFFFFUL
#define SEED_MASK 63

static const char PRE[] =
    "QIK-VRT|causal-light-cone|forward-half|quantum-causality-as-IaC"
    "|root=Goldkelch/qik-vrt|seedbits=6|v1";

static u32 rotr(u32 x, int n) { return ((x >> n) | (x << (32 - n))) & M32; }

static int preimage_len(void)
{
    int n = 0;
    while (PRE[n]) n++;
    return n;
}

static void sha256(const char *msg, int len, unsigned char out[32])
{
    static const u32 k[64] = {
        0x428a2f98UL,0x71374491UL,0xb5c0fbcfUL,0xe9b5dba5UL,0x3956c25bUL,0x59f111f1UL,0x923f82a4UL,0xab1c5ed5UL,
        0xd807aa98UL,0x12835b01UL,0x243185beUL,0x550c7dc3UL,0x72be5d74UL,0x80deb1feUL,0x9bdc06a7UL,0xc19bf174UL,
        0xe49b69c1UL,0xefbe4786UL,0x0fc19dc6UL,0x240ca1ccUL,0x2de92c6fUL,0x4a7484aaUL,0x5cb0a9dcUL,0x76f988daUL,
        0x983e5152UL,0xa831c66dUL,0xb00327c8UL,0xbf597fc7UL,0xc6e00bf3UL,0xd5a79147UL,0x06ca6351UL,0x14292967UL,
        0x27b70a85UL,0x2e1b2138UL,0x4d2c6dfcUL,0x53380d13UL,0x650a7354UL,0x766a0abbUL,0x81c2c92eUL,0x92722c85UL,
        0xa2bfe8a1UL,0xa81a664bUL,0xc24b8b70UL,0xc76c51a3UL,0xd192e819UL,0xd6990624UL,0xf40e3585UL,0x106aa070UL,
        0x19a4c116UL,0x1e376c08UL,0x2748774cUL,0x34b0bcb5UL,0x391c0cb3UL,0x4ed8aa4aUL,0x5b9cca4fUL,0x682e6ff3UL,
        0x748f82eeUL,0x78a5636fUL,0x84c87814UL,0x8cc70208UL,0x90befffaUL,0xa4506cebUL,0xbef9a3f7UL,0xc67178f2UL};
    u32 h[8]; unsigned char block[64]; u32 total_bits = (u32)len * 8UL; int i, padded = len + 1;
    h[0]=0x6a09e667UL;h[1]=0xbb67ae85UL;h[2]=0x3c6ef372UL;h[3]=0xa54ff53aUL;
    h[4]=0x510e527fUL;h[5]=0x9b05688cUL;h[6]=0x1f83d9abUL;h[7]=0x5be0cd19UL;
    while (padded % 64 != 56) padded++;
    padded += 8;
    for (i = 0; i < padded; i += 64) {
        u32 w[64]; u32 a,b,c,d,e,f,g,hh; int t;
        for (t = 0; t < 64; t++) {
            int pos = i + t; unsigned char v;
            if (pos < len) v = (unsigned char)msg[pos];
            else if (pos == len) v = 0x80;
            else if (pos >= padded - 8) {
                int idx = pos - (padded - 8);
                if (idx < 4) v = 0; else { int sh = (7 - idx) * 8; v = (unsigned char)((total_bits >> sh) & 0xFFUL); }
            } else v = 0;
            block[t] = v;
        }
        for (t = 0; t < 16; t++)
            w[t] = ((u32)block[t*4]<<24 | (u32)block[t*4+1]<<16 | (u32)block[t*4+2]<<8 | (u32)block[t*4+3]) & M32;
        for (t = 16; t < 64; t++) {
            u32 s0 = rotr(w[t-15],7)^rotr(w[t-15],18)^(w[t-15]>>3);
            u32 s1 = rotr(w[t-2],17)^rotr(w[t-2],19)^(w[t-2]>>10);
            w[t] = (w[t-16]+s0+w[t-7]+s1) & M32;
        }
        a=h[0];b=h[1];c=h[2];d=h[3];e=h[4];f=h[5];g=h[6];hh=h[7];
        for (t = 0; t < 64; t++) {
            u32 S1=rotr(e,6)^rotr(e,11)^rotr(e,25), ch=(e&f)^(~e&g), t1=(hh+S1+ch+k[t]+w[t])&M32;
            u32 S0=rotr(a,2)^rotr(a,13)^rotr(a,22), mj=(a&b)^(a&c)^(b&c), t2=(S0+mj)&M32;
            hh=g;g=f;f=e;e=(d+t1)&M32;d=c;c=b;b=a;a=(t1+t2)&M32;
        }
        h[0]=(h[0]+a)&M32;h[1]=(h[1]+b)&M32;h[2]=(h[2]+c)&M32;h[3]=(h[3]+d)&M32;
        h[4]=(h[4]+e)&M32;h[5]=(h[5]+f)&M32;h[6]=(h[6]+g)&M32;h[7]=(h[7]+hh)&M32;
    }
    for (i = 0; i < 8; i++) { out[i*4]=(unsigned char)((h[i]>>24)&0xFFUL); out[i*4+1]=(unsigned char)((h[i]>>16)&0xFFUL);
        out[i*4+2]=(unsigned char)((h[i]>>8)&0xFFUL); out[i*4+3]=(unsigned char)(h[i]&0xFFUL); }
}

/* exported to JavaScript: the 6-bit provenance seed, derived in-browser */
int qikvrt_seed(void)
{
    unsigned char d[32];
    sha256(PRE, preimage_len(), d);
    return d[31] & SEED_MASK;
}

int qikvrt_seed_bits(void) { return 6; }
