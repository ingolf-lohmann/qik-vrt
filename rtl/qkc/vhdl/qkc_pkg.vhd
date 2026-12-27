-- SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
-- Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
-- Commercial use is not licensed without a separate written agreement from the rights holder.
--
-- QKC1 package: the two ROM tables, loaded from the hex images that
-- tools/qikvrt_codec.py generates from the exact integer tables.
library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;
use std.textio.all;

package qkc_pkg is
    constant LB_MAX : integer := 960;
    type rom_t is array (natural range <>) of unsigned(15 downto 0);
    impure function load_rom(path : string; words : natural) return rom_t;
    function hex_digit(c : character) return natural;
end package;

package body qkc_pkg is
    function hex_digit(c : character) return natural is
    begin
        case c is
            when '0' to '9' => return character'pos(c) - character'pos('0');
            when 'a' to 'f' => return character'pos(c) - character'pos('a') + 10;
            when 'A' to 'F' => return character'pos(c) - character'pos('A') + 10;
            when others => return 0;
        end case;
    end function;

    impure function load_rom(path : string; words : natural) return rom_t is
        file f : text open read_mode is path;
        variable l : line;
        variable c : character;
        variable v : natural;
        variable rom : rom_t(0 to words - 1) := (others => (others => '0'));
    begin
        for i in 0 to words - 1 loop
            exit when endfile(f);
            readline(f, l);
            v := 0;
            for j in 1 to 4 loop
                read(l, c);
                v := v * 16 + hex_digit(c);
            end loop;
            rom(i) := to_unsigned(v, 16);
        end loop;
        return rom;
    end function;
end package body;
