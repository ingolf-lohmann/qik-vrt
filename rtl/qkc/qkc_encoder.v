// SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
// Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
// Commercial use is not licensed without a separate written agreement from the rights holder.
//
// QKC1 encoder, clocked. Produces the MODELLED body of tools/qikvrt_codec.py
// (and src/qkc.c) byte for byte.
//
//   context memory  open addressing, FNV-1a hash, exact key compare: the
//                   result does not depend on CAP as long as it is not full
//   datapath        qkc_datapath, one bit per clock once the path is loaded
//   coder           32-bit binary arithmetic coder, one output byte per clock
//
// Handshake: in_ready/in_valid/in_byte for input bytes, finish to flush the
// four final bytes, out_valid/out_byte for output, done at the end,
// overflow once the context memory is half full (the C core grows it
// instead); the bytes emitted until then are still exact.
`timescale 1ns/1ps
module qkc_encoder #(
    parameter integer K = 4,
    parameter integer CAPW = 18,                  // context memory: 2**CAPW cells
    parameter LOG_HEX = "qkc_log.hex",
    parameter SQUASH_HEX = "qkc_squash.hex"
) (
    input  wire       clk,
    input  wire       rst,
    input  wire [15:0] limit,
    input  wire       in_valid,
    input  wire [7:0] in_byte,
    output reg        in_ready,
    input  wire       finish,
    output reg        out_valid,
    output reg  [7:0] out_byte,
    output reg        done,
    output reg        overflow
);
    localparam integer CAP = 1 << CAPW;
    localparam integer KW = 5 + 8 + 8 * K;          // key: order, node, K context bytes
    localparam integer KMAX = K;                    // K >= 1 in this RTL

    localparam [3:0] S_IDLE = 0, S_HASH = 1, S_PROBE = 2, S_LOAD = 3, S_CODE = 4,
                     S_SHIFT = 5, S_FLUSH = 6, S_DONE = 7;

    // context memory
    reg          used   [0:CAP-1];
    reg [KW-1:0] keym   [0:CAP-1];
    reg [15:0]   n0m    [0:CAP-1];
    reg [15:0]   n1m    [0:CAP-1];
    reg [11:0]   lbm    [0:CAP-1];
    reg [CAPW:0] count;

    reg [3:0]  state;
    reg [7:0]  byte_r;
    reg [3:0]  bitpos;
    reg [8:0]  node;
    reg [7:0]  hist [0:KMAX-1];
    reg [4:0]  hlen;
    reg [4:0]  k;
    reg [CAPW-1:0] idx;
    reg [CAPW-1:0] path [0:K];
    reg [31:0] x1, x2;
    reg [2:0]  flushn;

    // datapath operands for the current bit
    reg  [16*(K+1)-1:0] n0_r, n1_r;
    reg  [12*(K+1)-1:0] lb_r;
    wire [15:0] p;
    wire [16*(K+1)-1:0] n0_n, n1_n;
    wire [12*(K+1)-1:0] lb_n;
    wire bit_cur = byte_r[bitpos[2:0]];

    qkc_datapath #(.K(K), .LOG_HEX(LOG_HEX), .SQUASH_HEX(SQUASH_HEX)) dp (
        .n0_in(n0_r), .n1_in(n1_r), .lb_in(lb_r), .limit(limit), .bit_in(bit_cur),
        .p(p), .n0_out(n0_n), .n1_out(n1_n), .lb_out(lb_n));

    // key of order kk at the current node: last kk bytes, zero-padded left
    function [KW-1:0] key_of;
        input [4:0] kk;
        integer i, back;
        reg [8*K-1:0] ctx;
        begin
            ctx = 0;
            for (i = 0; i < K; i = i + 1) begin
                back = kk - 1 - i;
                if (i < kk && back < hlen)
                    ctx[8*i +: 8] = hist[hlen - 1 - back];
            end
            key_of = {kk, node[7:0], ctx};
        end
    endfunction

    // FNV-1a over (order, node, kk context bytes), as cell_hash in src/qkc.c
    function [31:0] hash_of;
        input [4:0] kk;
        input [KW-1:0] key;
        integer i;
        reg [31:0] h;
        begin
            h = 32'd2166136261;
            h = (h ^ {27'd0, kk}) * 32'd16777619;
            h = (h ^ {24'd0, node[7:0]}) * 32'd16777619;
            for (i = 0; i < K; i = i + 1)
                if (i < kk) h = (h ^ {24'd0, key[8*i +: 8]}) * 32'd16777619;
            hash_of = h;
        end
    endfunction

    wire [31:0] range = x2 - x1;
    wire [31:0] xmid = x1 + (range >> 16) * p + (((range & 32'hFFFF) * p) >> 16);

    integer j;
    reg [KW-1:0] key_cur;
    always @(posedge clk) begin
        out_valid <= 1'b0;
        if (rst) begin
            state <= S_IDLE; in_ready <= 1'b1; done <= 1'b0; overflow <= 1'b0;
            node <= 9'd1; hlen <= 0; count <= 0; x1 <= 32'd0; x2 <= 32'hFFFFFFFF;
            for (j = 0; j < CAP; j = j + 1) used[j] <= 1'b0;
        end else begin
            case (state)
            S_IDLE: begin
                if (in_valid && in_ready) begin
                    byte_r <= in_byte; bitpos <= 4'd7; k <= 0;
                    in_ready <= 1'b0; state <= S_HASH;
                end else if (finish && in_ready) begin
                    in_ready <= 1'b0; flushn <= 3'd4; state <= S_FLUSH;
                end
            end
            S_HASH: begin
                key_cur = key_of(k);
                idx <= hash_of(k, key_cur[8*K-1:0]) & (CAP - 1);
                state <= S_PROBE;
            end
            S_PROBE: begin
                key_cur = key_of(k);
                if (!used[idx] || keym[idx] == key_cur) begin
                    if (!used[idx]) begin
                        if (count == CAP / 2) begin overflow <= 1'b1; state <= S_DONE; end  // load <= 1/2, as src/qkc.c
                        used[idx] <= 1'b1; keym[idx] <= key_cur;
                        n0m[idx] <= 16'd0; n1m[idx] <= 16'd0; lbm[idx] <= 12'd0;
                        count <= count + 1;
                    end
                    path[k] <= idx;
                    if (k == K) state <= S_LOAD; else begin k <= k + 1; state <= S_HASH; end
                end else begin
                    idx <= idx + 1;
                end
            end
            S_LOAD: begin
                for (j = 0; j <= K; j = j + 1) begin
                    n0_r[16*j +: 16] <= n0m[path[j]];
                    n1_r[16*j +: 16] <= n1m[path[j]];
                    lb_r[12*j +: 12] <= lbm[path[j]];
                end
                state <= S_CODE;
            end
            S_CODE: begin
                if (bit_cur) x2 <= xmid; else x1 <= xmid + 32'd1;
                for (j = 0; j <= K; j = j + 1) begin
                    n0m[path[j]] <= n0_n[16*j +: 16];
                    n1m[path[j]] <= n1_n[16*j +: 16];
                    lbm[path[j]] <= lb_n[12*j +: 12];
                end
                state <= S_SHIFT;
            end
            S_SHIFT: begin
                if (((x1 ^ x2) & 32'hFF000000) == 0) begin
                    out_valid <= 1'b1; out_byte <= x2[31:24];
                    x1 <= x1 << 8; x2 <= (x2 << 8) | 32'hFF;
                end else begin
                    if (node[7]) begin              // eighth bit of the byte
                        // byte complete: append it to the history
                        if (K > 0) begin
                            if (hlen == K) begin
                                for (j = 0; j < K - 1; j = j + 1) hist[j] <= hist[j + 1];
                                hist[K - 1] <= {node[6:0], bit_cur};
                            end else begin
                                hist[hlen] <= {node[6:0], bit_cur};
                                hlen <= hlen + 1;
                            end
                        end
                        node <= 9'd1; in_ready <= 1'b1; state <= S_IDLE;
                    end else begin
                        node <= {node[7:0], bit_cur}; bitpos <= bitpos - 1; k <= 0; state <= S_HASH;
                    end
                end
            end
            S_FLUSH: begin
                if (flushn == 0) begin done <= 1'b1; state <= S_DONE; end
                else begin
                    out_valid <= 1'b1; out_byte <= x1[31:24];
                    x1 <= x1 << 8; flushn <= flushn - 1;
                end
            end
            default: ;
            endcase
        end
    end
endmodule
