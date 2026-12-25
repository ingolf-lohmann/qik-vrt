/* SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0 */
/* Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic). */
/* Commercial use is not licensed without a separate written agreement from the rights holder. */
#include <stdlib.h>
#include <string.h>

#include "qikvrt/qkc.h"
#include "qikvrt/qkc_tables.h"

#define M32 0xFFFFFFFFUL
#define MODE_STORED 0
#define MODE_MODELLED 1

/* ---- model state: one cell per (order k, bit-tree node, k context bytes) ---- */

typedef struct {
    unsigned long n0, n1;
    int lb;                       /* log2 beta in 1/16 bit, |lb| <= QKC_LB_MAX */
    unsigned char used, k, node;
    unsigned char ctx[QKC_ORDER_MAX];
} qkc_cell;

typedef struct {
    qkc_cell *cells;
    size_t cap, count;
    int order;
    unsigned long limit;
    unsigned char hist[QKC_ORDER_MAX];
    int hlen;
    unsigned node;
    qkc_cell *path[QKC_ORDER_MAX + 1];
    long kt[QKC_ORDER_MAX + 1], pw[QKC_ORDER_MAX + 1];
} qkc_model;

static unsigned long cell_hash(int k, unsigned node, const unsigned char *ctx)
{
    unsigned long h = 2166136261UL;
    int i;
    h = ((h ^ (unsigned long)k) * 16777619UL) & M32;
    h = ((h ^ (unsigned long)node) * 16777619UL) & M32;
    for (i = 0; i < k; ++i) {
        h = ((h ^ (unsigned long)ctx[i]) * 16777619UL) & M32;
    }
    return h;
}

static qkc_cell *cell_slot(qkc_cell *cells, size_t cap, int k, unsigned node,
                           const unsigned char *ctx)
{
    size_t i = (size_t)(cell_hash(k, node, ctx) & (unsigned long)(cap - 1));
    for (;;) {
        qkc_cell *c = &cells[i];
        if (!c->used || (c->k == (unsigned char)k && c->node == (unsigned char)node
                         && memcmp(c->ctx, ctx, (size_t)k) == 0)) {
            return c;
        }
        i = (i + 1) & (cap - 1);
    }
}

static int model_grow(qkc_model *m)
{
    size_t cap = m->cap ? m->cap * 2 : 4096, i;
    qkc_cell *cells = (qkc_cell *)calloc(cap, sizeof(qkc_cell));
    if (cells == 0) {
        return QKC_E_MEMORY;
    }
    for (i = 0; i < m->cap; ++i) {
        if (m->cells[i].used) {
            qkc_cell *c = cell_slot(cells, cap, m->cells[i].k, m->cells[i].node, m->cells[i].ctx);
            *c = m->cells[i];
        }
    }
    free(m->cells);
    m->cells = cells;
    m->cap = cap;
    return QKC_OK;
}

static int model_init(qkc_model *m, int order, unsigned long limit)
{
    memset(m, 0, sizeof(*m));
    if (order < 0 || order > QKC_ORDER_MAX || limit < 2UL || limit > QKC_LIMIT_MAX) {
        return QKC_E_PARAMETERS;
    }
    m->order = order;
    m->limit = limit;
    m->node = 1U;
    return model_grow(m);
}

static long clamp16(long p)
{
    return p < 1L ? 1L : (p > 65535L ? 65535L : p);
}

/* Probability of a 1 bit, 1..65535 of 65536. */
static int model_p1(qkc_model *m, long *p)
{
    int k, d, i, err;
    unsigned char ctx[QKC_ORDER_MAX];
    if ((m->count + (size_t)m->order + 1U) * 2U > m->cap) {
        err = model_grow(m);          /* grow first: path pointers stay valid */
        if (err != QKC_OK) {
            return err;
        }
    }
    for (k = 0; k <= m->order; ++k) {
        qkc_cell *c;
        for (i = 0; i < k; ++i) {       /* last k bytes, zero-padded on the left */
            int back = k - 1 - i;
            ctx[i] = back < m->hlen ? m->hist[m->hlen - 1 - back] : 0;
        }
        c = cell_slot(m->cells, m->cap, k, m->node, ctx);
        if (!c->used) {
            c->used = 1;
            c->k = (unsigned char)k;
            c->node = (unsigned char)m->node;
            memcpy(c->ctx, ctx, (size_t)k);
            m->count++;
        }
        m->path[k] = c;
        m->kt[k] = clamp16((long)(((2UL * c->n1 + 1UL) * 65536UL) / (2UL * (c->n0 + c->n1) + 2UL)));
    }
    m->pw[m->order] = m->kt[m->order];
    for (d = m->order - 1; d >= 0; --d) {
        long child = m->pw[d + 1], diff = m->kt[d] - child;
        unsigned long s = (unsigned long)QKC_SQUASH[m->path[d]->lb + QKC_LB_MAX];
        if (diff >= 0) {
            m->pw[d] = clamp16(child + (long)(((unsigned long)diff * s) >> 16));
        } else {                        /* floor division of a negative product */
            m->pw[d] = clamp16(child - (long)((((unsigned long)(-diff)) * s + 65535UL) >> 16));
        }
    }
    *p = m->pw[0];
    return QKC_OK;
}

static int log_index(long q)
{
    int i = (int)(q >> 4);
    return i ? i : 1;
}

static void model_update(qkc_model *m, int bit)
{
    int d;
    for (d = 0; d < m->order; ++d) {
        long e = bit ? m->kt[d] : 65536L - m->kt[d];
        long w = bit ? m->pw[d + 1] : 65536L - m->pw[d + 1];
        int lb = m->path[d]->lb + QKC_LOG[log_index(e)] - QKC_LOG[log_index(w)];
        m->path[d]->lb = lb < -QKC_LB_MAX ? -QKC_LB_MAX : (lb > QKC_LB_MAX ? QKC_LB_MAX : lb);
    }
    for (d = 0; d <= m->order; ++d) {
        qkc_cell *c = m->path[d];
        if (bit) {
            c->n1++;
        } else {
            c->n0++;
        }
        if (c->n0 + c->n1 > m->limit) {
            c->n0 = (c->n0 + 1UL) / 2UL;
            c->n1 = (c->n1 + 1UL) / 2UL;
        }
    }
    m->node = (m->node << 1) | (unsigned)bit;
    if (m->node >= 256U) {
        if (m->order > 0) {
            if (m->hlen == m->order) {
                memmove(m->hist, m->hist + 1, (size_t)(m->order - 1));
                m->hlen--;
            }
            m->hist[m->hlen++] = (unsigned char)(m->node & 0xFFU);
        }
        m->node = 1U;
    }
}

/* floor(r * p / 65536) with no product wider than 32 bits */
static unsigned long mul16(unsigned long r, unsigned long p)
{
    return (r >> 16) * p + (((r & 0xFFFFUL) * p) >> 16);
}

/* ---- growable output buffer ---- */

typedef struct {
    unsigned char *data;
    size_t len, cap;
} qkc_buf;

static int buf_put(qkc_buf *b, unsigned char byte)
{
    if (b->len == b->cap) {
        size_t cap = b->cap ? b->cap * 2 : 256;
        unsigned char *data = (unsigned char *)realloc(b->data, cap);
        if (data == 0) {
            return QKC_E_MEMORY;
        }
        b->data = data;
        b->cap = cap;
    }
    b->data[b->len++] = byte;
    return QKC_OK;
}

int qkc_encode_body(const unsigned char *in, size_t n, int order, unsigned long limit,
                    unsigned char **out, size_t *outn)
{
    qkc_model m;
    qkc_buf b;
    unsigned long x1 = 0UL, x2 = M32;
    size_t i;
    int j, err = model_init(&m, order, limit);
    b.data = 0;
    b.len = b.cap = 0;
    for (i = 0; err == QKC_OK && i < n; ++i) {
        for (j = 7; err == QKC_OK && j >= 0; --j) {
            int bit = (in[i] >> j) & 1;
            long p;
            unsigned long xmid;
            err = model_p1(&m, &p);
            if (err != QKC_OK) {
                break;
            }
            xmid = x1 + mul16(x2 - x1, (unsigned long)p);
            if (bit) {
                x2 = xmid;
            } else {
                x1 = xmid + 1UL;
            }
            model_update(&m, bit);
            while (err == QKC_OK && ((x1 ^ x2) & 0xFF000000UL) == 0UL) {
                err = buf_put(&b, (unsigned char)(x2 >> 24));
                x1 = (x1 << 8) & M32;
                x2 = ((x2 << 8) & M32) | 0xFFUL;
            }
        }
    }
    for (j = 3; err == QKC_OK && j >= 0; --j) {
        err = buf_put(&b, (unsigned char)((x1 >> (8 * j)) & 0xFFUL));
    }
    free(m.cells);
    if (err != QKC_OK) {
        free(b.data);
        return err;
    }
    *out = b.data;
    *outn = b.len;
    return QKC_OK;
}

int qkc_decode_body(const unsigned char *code, size_t codelen, size_t n, int order,
                    unsigned long limit, unsigned char *out)
{
    qkc_model m;
    unsigned long x1 = 0UL, x2 = M32, x = 0UL;
    size_t i, pos;
    int j, err = model_init(&m, order, limit);
    for (pos = 0; pos < 4; ++pos) {
        x = (x << 8) | (pos < codelen ? (unsigned long)code[pos] : 0UL);
    }
    for (i = 0; err == QKC_OK && i < n; ++i) {
        unsigned byte = 0U;
        for (j = 0; j < 8; ++j) {
            long p;
            unsigned long xmid;
            int bit;
            err = model_p1(&m, &p);
            if (err != QKC_OK) {
                break;
            }
            xmid = x1 + mul16(x2 - x1, (unsigned long)p);
            bit = x <= xmid;
            if (bit) {
                x2 = xmid;
            } else {
                x1 = xmid + 1UL;
            }
            model_update(&m, bit);
            byte = (byte << 1) | (unsigned)bit;
            while (((x1 ^ x2) & 0xFF000000UL) == 0UL) {
                x1 = (x1 << 8) & M32;
                x2 = ((x2 << 8) & M32) | 0xFFUL;
                x = ((x << 8) & M32) | (pos < codelen ? (unsigned long)code[pos] : 0UL);
                pos++;
            }
        }
        out[i] = (unsigned char)byte;
    }
    free(m.cells);
    return err;
}

/* ---- container ---- */

unsigned long qkc_crc32(const unsigned char *data, size_t n)
{
    unsigned long table[256], crc = M32;
    unsigned long c;
    size_t i;
    int k;
    for (i = 0; i < 256; ++i) {
        c = (unsigned long)i;
        for (k = 0; k < 8; ++k) {
            c = (c & 1UL) ? (0xEDB88320UL ^ (c >> 1)) : (c >> 1);
        }
        table[i] = c;
    }
    for (i = 0; i < n; ++i) {
        crc = table[(crc ^ data[i]) & 0xFFUL] ^ (crc >> 8);
    }
    return (crc ^ M32) & M32;
}

static size_t put_varint(unsigned char *p, unsigned long v)
{
    size_t n = 0;
    do {
        unsigned char byte = (unsigned char)(v & 0x7FUL);
        v >>= 7;
        p[n++] = (unsigned char)(byte | (v ? 0x80U : 0U));
    } while (v);
    return n;
}

static int get_varint(const unsigned char *p, size_t len, size_t *pos, unsigned long *v)
{
    unsigned long value = 0UL;
    int shift = 0;
    for (;;) {
        unsigned char byte;
        if (*pos >= len || shift > 28) {
            return QKC_E_FORMAT;
        }
        byte = p[(*pos)++];
        value |= (unsigned long)(byte & 0x7FU) << shift;
        shift += 7;
        if (!(byte & 0x80U)) {
            *v = value;
            return QKC_OK;
        }
    }
}

static size_t put_crc(unsigned char *p, unsigned long crc)
{
    p[0] = (unsigned char)(crc >> 24);
    p[1] = (unsigned char)(crc >> 16);
    p[2] = (unsigned char)(crc >> 8);
    p[3] = (unsigned char)crc;
    return 4;
}

int qkc_compress(const unsigned char *in, size_t n, int order, unsigned long limit,
                 unsigned char **out, size_t *outn)
{
    unsigned char head[QKC_HEADER_MAX];
    unsigned char *body = 0, *blob;
    size_t bodyn = 0, h = 0, total;
    unsigned long crc = qkc_crc32(in, n);
    int err = QKC_OK, modelled = 0;
    if (n > 0) {
        err = qkc_encode_body(in, n, order, limit, &body, &bodyn);
        if (err != QKC_OK) {
            return err;
        }
        modelled = 1;
    }
    memcpy(head, "QKC1", 4);
    if (modelled) {
        size_t hm = 5, hs = 5;
        unsigned char tmp[10];
        hm += put_varint(tmp, (unsigned long)order) + put_varint(tmp, limit)
              + put_varint(tmp, (unsigned long)n);
        hs += put_varint(tmp, (unsigned long)n);
        /* MODELLED only when strictly shorter than STORED, as in Python */
        modelled = hm + 4 + bodyn < hs + 4 + n;
    }
    head[4] = (unsigned char)(modelled ? MODE_MODELLED : MODE_STORED);
    h = 5;
    if (modelled) {
        h += put_varint(head + h, (unsigned long)order);
        h += put_varint(head + h, limit);
    }
    h += put_varint(head + h, (unsigned long)n);
    h += put_crc(head + h, crc);
    total = h + (modelled ? bodyn : n);
    blob = (unsigned char *)malloc(total ? total : 1);
    if (blob == 0) {
        free(body);
        return QKC_E_MEMORY;
    }
    memcpy(blob, head, h);
    if (modelled) {
        memcpy(blob + h, body, bodyn);
    } else if (n) {
        memcpy(blob + h, in, n);
    }
    free(body);
    *out = blob;
    *outn = total;
    return err;
}

int qkc_decompress(const unsigned char *blob, size_t len, unsigned char **out, size_t *outn)
{
    size_t pos = 5;
    unsigned long order = 0UL, limit = 0UL, n = 0UL, crc;
    unsigned char *data;
    int err;
    if (len < 5 || memcmp(blob, "QKC1", 4) != 0) {
        return QKC_E_FORMAT;
    }
    if (blob[4] != MODE_STORED && blob[4] != MODE_MODELLED) {
        return blob[4] <= 3 ? QKC_E_HOST_MODE : QKC_E_FORMAT;
    }
    if (blob[4] == MODE_MODELLED) {
        if ((err = get_varint(blob, len, &pos, &order)) != QKC_OK ||
            (err = get_varint(blob, len, &pos, &limit)) != QKC_OK) {
            return err;
        }
    }
    if ((err = get_varint(blob, len, &pos, &n)) != QKC_OK) {
        return err;
    }
    if (pos + 4 > len) {
        return QKC_E_FORMAT;
    }
    crc = ((unsigned long)blob[pos] << 24) | ((unsigned long)blob[pos + 1] << 16)
        | ((unsigned long)blob[pos + 2] << 8) | (unsigned long)blob[pos + 3];
    pos += 4;
    if (blob[4] == MODE_STORED && len - pos != (size_t)n) {
        return QKC_E_FORMAT;
    }
    data = (unsigned char *)malloc(n ? (size_t)n : 1);
    if (data == 0) {
        return QKC_E_MEMORY;
    }
    if (blob[4] == MODE_STORED) {
        memcpy(data, blob + pos, (size_t)n);
    } else {
        err = qkc_decode_body(blob + pos, len - pos, (size_t)n, (int)order, limit, data);
        if (err != QKC_OK) {
            free(data);
            return err;
        }
    }
    if (qkc_crc32(data, (size_t)n) != crc) {
        free(data);
        return QKC_E_CRC;
    }
    *out = data;
    *outn = (size_t)n;
    return QKC_OK;
}
