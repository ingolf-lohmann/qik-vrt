// SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
// Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
// Commercial use is not licensed without a separate written agreement from the rights holder.
//
// FPGA wrapper of the parallel stage for place and route: operands shift in
// serially, one register stage in front of and behind qkc_datapath, results
// shift out. Few pins; the measured Fmax is that of the datapath.
`timescale 1ns/1ps
module qkc_datapath_fpga #(parameter integer K = 4) (
    input  wire clk,
    input  wire sin,
    input  wire load,
    output wire sout
);
    localparam integer W_IN  = 16 * (K + 1) * 2 + 12 * (K + 1) + 16 + 1;
    localparam integer W_OUT = 16 + 16 * (K + 1) * 2 + 12 * (K + 1);
    reg  [W_IN-1:0]  shift_in;
    reg  [W_IN-1:0]  op;
    reg  [W_OUT-1:0] res, shift_out;
    wire [15:0] p;
    wire [16*(K+1)-1:0] n0o, n1o;
    wire [12*(K+1)-1:0] lbo;
    qkc_datapath #(.K(K)) dp (
        .n0_in(op[0 +: 16*(K+1)]), .n1_in(op[16*(K+1) +: 16*(K+1)]),
        .lb_in(op[32*(K+1) +: 12*(K+1)]), .limit(op[44*(K+1) +: 16]), .bit_in(op[W_IN-1]),
        .p(p), .n0_out(n0o), .n1_out(n1o), .lb_out(lbo));
    always @(posedge clk) begin
        shift_in <= {shift_in[W_IN-2:0], sin};
        op <= load ? shift_in : op;
        res <= {p, n0o, n1o, lbo};
        shift_out <= load ? res : {shift_out[W_OUT-2:0], 1'b0};
    end
    assign sout = shift_out[W_OUT-1];
endmodule
