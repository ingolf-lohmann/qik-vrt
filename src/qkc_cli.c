/* SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0 */
/* Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic). */
/* Commercial use is not licensed without a separate written agreement from the rights holder. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "qikvrt/qkc.h"

static unsigned char *slurp(const char *path, size_t *n)
{
    FILE *f = fopen(path, "rb");
    unsigned char *data = 0;
    size_t cap = 0, len = 0, got;
    if (f == 0) {
        return 0;
    }
    for (;;) {
        if (len == cap) {
            unsigned char *more;
            cap = cap ? cap * 2 : 65536;
            more = (unsigned char *)realloc(data, cap);
            if (more == 0) {
                free(data);
                fclose(f);
                return 0;
            }
            data = more;
        }
        got = fread(data + len, 1, cap - len, f);
        len += got;
        if (got == 0) {
            break;
        }
    }
    fclose(f);
    *n = len;
    return data ? data : (unsigned char *)malloc(1);
}

int main(int argc, char **argv)
{
    unsigned char *in, *out = 0;
    size_t n = 0, outn = 0;
    int err, order = QKC_DEFAULT_ORDER;
    FILE *f;
    if (argc == 5 && strcmp(argv[1], "compress") == 0) {
        order = atoi(argv[4]);
    } else if (argc != 4 || (strcmp(argv[1], "compress") != 0 && strcmp(argv[1], "decompress") != 0)) {
        fputs("usage: qkc compress|decompress <in> <out> [order]\n", stderr);
        return 2;
    }
    in = slurp(argv[2], &n);
    if (in == 0) {
        fputs("qkc: cannot read input\n", stderr);
        return 2;
    }
    err = argv[1][0] == 'c' ? qkc_compress(in, n, order, QKC_LIMIT_MAX, &out, &outn)
                            : qkc_decompress(in, n, &out, &outn);
    free(in);
    if (err != QKC_OK) {
        fprintf(stderr, "qkc: error %d\n", err);
        return 1;
    }
    f = fopen(argv[3], "wb");
    if (f == 0 || fwrite(out, 1, outn, f) != outn || fclose(f) != 0) {
        fputs("qkc: cannot write output\n", stderr);
        free(out);
        return 1;
    }
    free(out);
    return 0;
}
