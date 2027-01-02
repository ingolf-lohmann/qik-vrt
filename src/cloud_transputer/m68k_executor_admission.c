/* SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0 */
/* Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic). */
/* Admission decision of the virtual Mega ST executor, run as MC68000 code.
 *
 * D0 is the invariant boundary decision, D4 the effect-ack state
 * (policy/QIKVRT_CLOUD_TRANSPUTER_V1.json). An obligation may be executed only
 * for D0=NOOP (no boundary objection) together with D4=EFFECT_ACK_CONTINUE.
 * This program never emits EFFECT_ACK_DONE: executing is not verifying. */
#include <stdio.h>
#include <stdlib.h>

enum { NOOP = 0, HOLD = 1, REOBSERVE = 2, REQUEST_AUTHORITY = 3 };
enum { NACK = 0, ACK_CONTINUE = 1, ACK_ISOLATE = 2, ACK_BLOCK = 3 };
enum { WORK, AUTHORIZED, GATE_OPEN, CAPABLE, IDENTITY, LEASE, PRESENTED, CURRENT, INPUTS };

static int parse(const char *text, long *value)
{
    char *end;
    if (*text < '0' || *text > '9') return 0;
    *value = strtol(text, &end, 10);
    return *end == '\0' && *value >= 0 && *value < 2147483647L;
}

int main(int argc, char **argv)
{
    long in[INPUTS];
    int i, d0, d4;
    if (argc != INPUTS + 1) return 64;
    for (i = 0; i < INPUTS; i++) {
        if (!parse(argv[i + 1], &in[i])) return 64;
        if (i < PRESENTED && in[i] > 1) return 64;
    }
    if (!in[WORK]) { d0 = NOOP; d4 = NACK; }
    else if (!in[AUTHORIZED] || !in[GATE_OPEN]) { d0 = REQUEST_AUTHORITY; d4 = ACK_BLOCK; }
    else if (!in[IDENTITY] || in[PRESENTED] < 1 || in[PRESENTED] != in[CURRENT]) { d0 = REOBSERVE; d4 = ACK_ISOLATE; }
    else if (!in[CAPABLE] || !in[LEASE]) { d0 = HOLD; d4 = NACK; }
    else { d0 = NOOP; d4 = ACK_CONTINUE; }
#ifdef __m68k__
    puts("ARCH=MC68000_FAMILY");
#else
    puts("ARCH=NON_M68K");
#endif
    printf("D0=%d D4=%d\n", d0, d4);
    return 0;
}
