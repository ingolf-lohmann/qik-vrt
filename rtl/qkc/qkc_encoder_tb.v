// SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
// Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
// Testbench: +in=<bytes file> +out=<hex lines>; writes the MODELLED body.
`timescale 1ns/1ps
module qkc_encoder_tb;
    parameter integer K = 4;
    reg clk = 0, rst = 1, in_valid = 0, finish = 0;
    reg [7:0] in_byte = 0;
    wire in_ready, out_valid, done, overflow;
    wire [7:0] out_byte;
    reg [1023:0] in_path, out_path;
    integer fin, fout, c, cycles;
    qkc_encoder #(.K(K)) dut (.clk(clk), .rst(rst), .limit(16'd32767), .in_valid(in_valid),
        .in_byte(in_byte), .in_ready(in_ready), .finish(finish), .out_valid(out_valid),
        .out_byte(out_byte), .done(done), .overflow(overflow));
    always #5 clk = ~clk;
    always @(posedge clk) if (out_valid) $fwrite(fout, "%02x\n", out_byte);
    initial begin
        if (!$value$plusargs("in=%s", in_path) || !$value$plusargs("out=%s", out_path)) begin
            $display("usage: +in=<file> +out=<file>"); $finish;
        end
        fin = $fopen(in_path, "rb"); fout = $fopen(out_path, "w");
        cycles = 0;
        @(posedge clk); @(posedge clk); rst <= 0;
        c = $fgetc(fin);
        while (c >= 0) begin
            @(posedge clk);
            if (in_ready && !in_valid) begin in_byte <= c[7:0]; in_valid <= 1; end
            else if (in_valid) begin in_valid <= 0; c = $fgetc(fin); end
        end
        @(posedge clk); in_valid <= 0;
        wait (in_ready); @(posedge clk); finish <= 1;
        wait (done || overflow); @(posedge clk);
        if (overflow) $display("OVERFLOW");
        $fclose(fout); $finish;
    end
    always @(posedge clk) begin cycles = cycles + 1; if (cycles > 400000000) begin $display("TIMEOUT state=%0d in_ready=%0d", dut.state, in_ready); $finish; end end
endmodule
