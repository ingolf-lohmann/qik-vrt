# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
# Commercial use is not licensed without a separate written agreement from the rights holder.
#
# QKC1 codec image: the ANSI C (C90) core, built natively and for the
# Motorola 68000, with the Python specification that uses the native library.
# A new image of its own; historical deployment originals stay intact.
FROM debian:bookworm-slim AS qkc-builder
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
      gcc libc6-dev gcc-m68k-linux-gnu libc6-dev-m68k-cross binutils-m68k-linux-gnu \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /src
COPY include/qikvrt/qkc.h include/qikvrt/qkc_tables.h /src/include/qikvrt/
COPY src/qkc.c src/qkc_cli.c /src/
RUN set -eux; \
    mkdir -p /out/m68k; \
    gcc -std=c90 -pedantic-errors -Wall -Wextra -Werror -O2 -I/src/include /src/qkc.c /src/qkc_cli.c -o /out/qkc; \
    gcc -std=c90 -pedantic-errors -Wall -Wextra -Werror -O2 -fPIC -shared -I/src/include /src/qkc.c -o /out/libqkc.so; \
    m68k-linux-gnu-gcc -m68000 -static -std=c90 -pedantic-errors -Wall -Wextra -Werror -O2 -I/src/include /src/qkc.c /src/qkc_cli.c -o /out/m68k/qkc; \
    /out/qkc compress /src/qkc.c /tmp/qkc.qkc; /out/qkc decompress /tmp/qkc.qkc /tmp/qkc.back; cmp /src/qkc.c /tmp/qkc.back; \
    (cd /out && sha256sum qkc libqkc.so m68k/qkc > qkc.sha256)

FROM python:3.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1
RUN apt-get update && apt-get install -y --no-install-recommends qemu-user \
    && rm -rf /var/lib/apt/lists/* \
    && useradd -r -u 10001 qikvrt
WORKDIR /opt/qikvrt
COPY tools/qikvrt_codec.py /opt/qikvrt/tools/qikvrt_codec.py
COPY --from=qkc-builder /out/qkc /usr/local/bin/qkc
# tools/qikvrt_codec.py uses the C core when <repository>/build/libqkc.so exists
COPY --from=qkc-builder /out/libqkc.so /opt/qikvrt/build/libqkc.so
COPY --from=qkc-builder /out/m68k/qkc /opt/qikvrt/runtime/m68k/qkc
COPY --from=qkc-builder /out/qkc.sha256 /opt/qikvrt/runtime/qkc.sha256
RUN set -eux; cd /opt/qikvrt; \
    python3 -B -c "import sys; sys.path.insert(0, 'tools'); import qikvrt_codec as C; d = open('tools/qikvrt_codec.py','rb').read(); assert C._native() is not None; assert C.decompress(C.compress(d)) == d"; \
    qemu-m68k runtime/m68k/qkc compress tools/qikvrt_codec.py /tmp/a.qkc; qkc compress tools/qikvrt_codec.py /tmp/b.qkc; cmp /tmp/a.qkc /tmp/b.qkc
USER 10001:10001
ENTRYPOINT ["qkc"]
