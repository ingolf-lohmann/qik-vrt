-- SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
-- Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
-- Testbench: generics IN_HEX (one input byte per line, hex) and OUT_HEX.
library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;
use std.textio.all;
use work.qkc_pkg.all;

entity qkc_encoder_tb is
    generic (K : positive := 4; IN_HEX : string := "in.hex"; OUT_HEX : string := "out.hex");
end entity;

architecture sim of qkc_encoder_tb is
    signal clk : std_logic := '0';
    signal rst, in_valid, finish : std_logic := '0';
    signal in_byte, out_byte : unsigned(7 downto 0) := (others => '0');
    signal in_ready, out_valid, done, overflow : std_logic;
    signal stop : boolean := false;
    file fout : text open write_mode is OUT_HEX;
begin
    clk <= not clk after 5 ns when not stop else clk;

    dut : entity work.qkc_encoder
        generic map (K => K)
        port map (clk => clk, rst => rst, limit => to_unsigned(32767, 16), in_valid => in_valid,
                  in_byte => in_byte, in_ready => in_ready, finish => finish, out_valid => out_valid,
                  out_byte => out_byte, done => done, overflow => overflow);

    record_out : process (clk)
        variable l : line;
        constant HEXC : string(1 to 16) := "0123456789abcdef";
    begin
        if rising_edge(clk) and out_valid = '1' then
            write(l, HEXC(to_integer(out_byte(7 downto 4)) + 1));
            write(l, HEXC(to_integer(out_byte(3 downto 0)) + 1));
            writeline(fout, l);
        end if;
    end process;

    drive : process
        file fin : text open read_mode is IN_HEX;
        variable l : line;
        variable c1, c2 : character;
    begin
        rst <= '1';
        wait until rising_edge(clk); wait until rising_edge(clk);
        rst <= '0';
        while not endfile(fin) loop
            readline(fin, l);
            read(l, c1); read(l, c2);
            wait until rising_edge(clk) and in_ready = '1';
            in_byte <= to_unsigned(hex_digit(c1) * 16 + hex_digit(c2), 8);
            in_valid <= '1';
            wait until rising_edge(clk);
            in_valid <= '0';
            wait until rising_edge(clk);
        end loop;
        wait until rising_edge(clk) and in_ready = '1';
        finish <= '1';
        wait until rising_edge(clk) and (done = '1' or overflow = '1');
        if overflow = '1' then report "OVERFLOW" severity note; end if;
        wait until rising_edge(clk);
        stop <= true;
        wait;
    end process;
end architecture;
