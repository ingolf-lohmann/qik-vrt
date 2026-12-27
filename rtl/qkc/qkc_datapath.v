// SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
// Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
// Commercial use is not licensed without a separate written agreement from the rights holder.
//
// QKC1 parallel stage: one bit of context-tree weighting in one clock.
// Purely combinational and synthesizable. Bit-identical to _Model in
// tools/qikvrt_codec.py and to model_p1/model_update in src/qkc.c.
//
// For the K+1 nodes of the context path (order 0..K) it computes in parallel
//   kt_d = (2 n1 + 1) * 65536 / (2 (n0 + n1) + 2)          K+1 dividers
// then the mixing chain from the deepest node up
//   pw_K = kt_K,  pw_d = pw_{d+1} + floor((kt_d - pw_{d+1}) * SQUASH[lb_d] / 65536)
// and, for the coded bit, the new state of every node
//   lb_d += LOG[e >> 4] - LOG[w >> 4],  counts += bit, halved above limit.
// ROM 1 (LOG, 4096 x 16) and ROM 2 (SQUASH, 1921 x 16) come from the exact
// tables of tools/qikvrt_codec.py (python3 -B tools/qikvrt_codec.py hex-tables rtl/qkc).
`timescale 1ns/1ps
module qkc_datapath #(
    parameter integer K = 4,
    parameter LOG_HEX = "qkc_log.hex",
    parameter SQUASH_HEX = "qkc_squash.hex"
) (
    input  wire [16*(K+1)-1:0] n0_in,
    input  wire [16*(K+1)-1:0] n1_in,
    input  wire [12*(K+1)-1:0] lb_in,     // signed, |lb| <= 960
    input  wire [15:0]         limit,
    input  wire                bit_in,
    output reg  [15:0]         p,         // probability of a 1 bit, 1..65535
    output reg  [16*(K+1)-1:0] n0_out,
    output reg  [16*(K+1)-1:0] n1_out,
    output reg  [12*(K+1)-1:0] lb_out
);
    localparam integer LB_MAX = 960;

    reg [15:0] rom_log [0:4095];
    reg [15:0] rom_sq  [0:1920];
    initial begin
        $readmemh(LOG_HEX, rom_log);
        $readmemh(SQUASH_HEX, rom_sq);
    end

    reg [16:0] kt [0:K];
    reg [16:0] pw [0:K];

    integer d;
    reg [33:0] num, q;
    reg [17:0] den;
    reg [16:0] mag, e, w;
    reg [15:0] s;
    reg [33:0] prod;
    reg signed [19:0] t;
    reg signed [12:0] lb;
    reg signed [15:0] le, lw;
    reg signed [15:0] lbn;
    reg [11:0] ie, iw;
    reg [16:0] c0, c1;

    always @* begin
        // K+1 KT estimators, all in parallel
        for (d = 0; d <= K; d = d + 1) begin
            num = ({18'd0, n1_in[16*d +: 16]} * 2 + 1) << 16;
            den = ({2'd0, n0_in[16*d +: 16]} + {2'd0, n1_in[16*d +: 16]}) * 2 + 2;
            q = num / den;
            kt[d] = (q < 1) ? 17'd1 : ((q > 65535) ? 17'd65535 : q[16:0]);
        end
        // mixing chain, deepest node first
        pw[K] = kt[K];
        for (d = K - 1; d >= 0; d = d - 1) begin
            lb = $signed(lb_in[12*d +: 12]);
            s = rom_sq[lb + LB_MAX];
            if (kt[d] >= pw[d+1]) begin
                mag = kt[d] - pw[d+1];
                prod = mag * s;
                t = $signed({3'd0, pw[d+1]}) + $signed({3'd0, prod[32:16]});
            end else begin                       // floor of a negative product
                mag = pw[d+1] - kt[d];
                prod = mag * s + 65535;
                t = $signed({3'd0, pw[d+1]}) - $signed({3'd0, prod[32:16]});
            end
            pw[d] = (t < 1) ? 17'd1 : ((t > 65535) ? 17'd65535 : t[16:0]);
        end
        p = pw[0][15:0];

        // new state of every node for the coded bit
        for (d = 0; d <= K; d = d + 1) begin
            lb = $signed(lb_in[12*d +: 12]);
            if (d < K) begin
                e = bit_in ? kt[d] : 17'd65536 - kt[d];
                w = bit_in ? pw[d+1] : 17'd65536 - pw[d+1];
                ie = (e[15:4] == 0) ? 12'd1 : e[15:4];
                iw = (w[15:4] == 0) ? 12'd1 : w[15:4];
                le = $signed(rom_log[ie]);
                lw = $signed(rom_log[iw]);
                lbn = lb + le - lw;
                if (lbn < -LB_MAX) lbn = -LB_MAX;
                if (lbn > LB_MAX) lbn = LB_MAX;
                lb_out[12*d +: 12] = lbn[11:0];
            end else begin
                lb_out[12*d +: 12] = lb_in[12*d +: 12];
            end
            c0 = {1'b0, n0_in[16*d +: 16]} + (bit_in ? 17'd0 : 17'd1);
            c1 = {1'b0, n1_in[16*d +: 16]} + (bit_in ? 17'd1 : 17'd0);
            if (c0 + c1 > {1'b0, limit}) begin
                c0 = (c0 + 1) >> 1;
                c1 = (c1 + 1) >> 1;
            end
            n0_out[16*d +: 16] = c0[15:0];
            n1_out[16*d +: 16] = c1[15:0];
        end
    end
endmodule
