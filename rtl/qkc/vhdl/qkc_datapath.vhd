-- SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
-- Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
-- Commercial use is not licensed without a separate written agreement from the rights holder.
--
-- QKC1 parallel stage in VHDL-2008, combinational: one bit of context-tree
-- weighting. Bit-identical to rtl/qkc/qkc_datapath.v, src/qkc.c and the
-- Python specification tools/qikvrt_codec.py.
library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;
use work.qkc_pkg.all;

entity qkc_datapath is
    generic (
        K          : positive := 4;
        LOG_HEX    : string := "qkc_log.hex";
        SQUASH_HEX : string := "qkc_squash.hex");
    port (
        n0_in  : in  unsigned(16 * (K + 1) - 1 downto 0);
        n1_in  : in  unsigned(16 * (K + 1) - 1 downto 0);
        lb_in  : in  signed(12 * (K + 1) - 1 downto 0);
        limit  : in  unsigned(15 downto 0);
        bit_in : in  std_logic;
        p      : out unsigned(15 downto 0);
        n0_out : out unsigned(16 * (K + 1) - 1 downto 0);
        n1_out : out unsigned(16 * (K + 1) - 1 downto 0);
        lb_out : out signed(12 * (K + 1) - 1 downto 0));
end entity;

architecture rtl of qkc_datapath is
    constant ROM_LOG : rom_t(0 to 4095) := load_rom(LOG_HEX, 4096);
    constant ROM_SQ  : rom_t(0 to 2 * LB_MAX) := load_rom(SQUASH_HEX, 2 * LB_MAX + 1);
    type prob_t is array (0 to K) of unsigned(16 downto 0);
begin
    process (n0_in, n1_in, lb_in, limit, bit_in)
        variable kt, pw : prob_t;
        variable n0, n1 : unsigned(15 downto 0);
        variable num, q : unsigned(33 downto 0);
        variable den : unsigned(17 downto 0);
        variable mag, e, w : unsigned(16 downto 0);
        variable s : unsigned(15 downto 0);
        variable prod : unsigned(33 downto 0);
        variable t : integer;
        variable lb, lbn, le, lw : integer;
        variable ie, iw : natural;
        variable c0, c1 : unsigned(16 downto 0);
    begin
        -- K+1 KT estimators in parallel
        for d in 0 to K loop
            n0 := n0_in(16 * d + 15 downto 16 * d);
            n1 := n1_in(16 * d + 15 downto 16 * d);
            num := shift_left(shift_left(resize(n1, 34), 1) + 1, 16);
            den := shift_left(resize(n0, 18) + resize(n1, 18), 1) + 2;
            q := num / resize(den, 34);
            if q < 1 then kt(d) := to_unsigned(1, 17);
            elsif q > 65535 then kt(d) := to_unsigned(65535, 17);
            else kt(d) := q(16 downto 0);
            end if;
        end loop;
        -- mixing chain, deepest node first
        pw(K) := kt(K);
        for d in K - 1 downto 0 loop
            lb := to_integer(lb_in(12 * d + 11 downto 12 * d));
            s := ROM_SQ(lb + LB_MAX);
            if kt(d) >= pw(d + 1) then
                mag := kt(d) - pw(d + 1);
                prod := resize(mag * s, 34);
                t := to_integer(pw(d + 1)) + to_integer(prod(32 downto 16));
            else                                   -- floor of a negative product
                mag := pw(d + 1) - kt(d);
                prod := resize(mag * s, 34) + 65535;
                t := to_integer(pw(d + 1)) - to_integer(prod(32 downto 16));
            end if;
            if t < 1 then t := 1; elsif t > 65535 then t := 65535; end if;
            pw(d) := to_unsigned(t, 17);
        end loop;
        p <= pw(0)(15 downto 0);

        -- new state of every node for the coded bit
        for d in 0 to K loop
            lb := to_integer(lb_in(12 * d + 11 downto 12 * d));
            if d < K then
                if bit_in = '1' then e := kt(d); w := pw(d + 1);
                else e := 65536 - kt(d); w := 65536 - pw(d + 1);
                end if;
                ie := to_integer(e(15 downto 4)); if ie = 0 then ie := 1; end if;
                iw := to_integer(w(15 downto 4)); if iw = 0 then iw := 1; end if;
                le := to_integer(signed(ROM_LOG(ie)));
                lw := to_integer(signed(ROM_LOG(iw)));
                lbn := lb + le - lw;
                if lbn < -LB_MAX then lbn := -LB_MAX; elsif lbn > LB_MAX then lbn := LB_MAX; end if;
                lb_out(12 * d + 11 downto 12 * d) <= to_signed(lbn, 12);
            else
                lb_out(12 * d + 11 downto 12 * d) <= lb_in(12 * d + 11 downto 12 * d);
            end if;
            c0 := resize(n0_in(16 * d + 15 downto 16 * d), 17);
            c1 := resize(n1_in(16 * d + 15 downto 16 * d), 17);
            if bit_in = '1' then c1 := c1 + 1; else c0 := c0 + 1; end if;
            if c0 + c1 > resize(limit, 17) then
                c0 := shift_right(c0 + 1, 1);
                c1 := shift_right(c1 + 1, 1);
            end if;
            n0_out(16 * d + 15 downto 16 * d) <= c0(15 downto 0);
            n1_out(16 * d + 15 downto 16 * d) <= c1(15 downto 0);
        end loop;
    end process;
end architecture;
