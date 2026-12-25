/* SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0 */
/* Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic). */
/* Commercial use is not licensed without a separate written agreement from the rights holder. */
#ifndef QIKVRT_QKC_H
#define QIKVRT_QKC_H

#include <stddef.h>

/* QKC1 universal lossless codec, ANSI C (C90) core.
 *
 * Bit-identical to tools/qikvrt_codec.py for the STORED and MODELLED modes.
 * The model is integers only: context-tree weighting with KT estimators,
 * two ROM tables (include/qikvrt/qkc_tables.h), adders, one 16x16
 * multiplier and shifts. No floating point, no wider than 32-bit products.
 * The DICTIONARY (LZMA2) and BLOCK_SORT (bzip2) modes of the Python
 * container are host-library modes; this core reports QKC_E_HOST_MODE. */

#define QKC_ORDER_MAX 16
#define QKC_LIMIT_MAX 32767UL
#define QKC_DEFAULT_ORDER 4
#define QKC_HEADER_MAX 29

#define QKC_OK 0
#define QKC_E_PARAMETERS 1
#define QKC_E_MEMORY 2
#define QKC_E_FORMAT 3
#define QKC_E_CRC 4
#define QKC_E_HOST_MODE 5

unsigned long qkc_crc32(const unsigned char *data, size_t n);

/* Model code of `n` bytes; *out is allocated with malloc. */
int qkc_encode_body(const unsigned char *in, size_t n, int order, unsigned long limit,
                    unsigned char **out, size_t *outn);
int qkc_decode_body(const unsigned char *code, size_t codelen, size_t n, int order,
                    unsigned long limit, unsigned char *out);

/* Container: the shorter of STORED and MODELLED; never more than
 * n + QKC_HEADER_MAX bytes. */
int qkc_compress(const unsigned char *in, size_t n, int order, unsigned long limit,
                 unsigned char **out, size_t *outn);
int qkc_decompress(const unsigned char *blob, size_t len, unsigned char **out, size_t *outn);

#endif
