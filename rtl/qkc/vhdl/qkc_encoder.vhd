-- SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
-- Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
-- Commercial use is not licensed without a separate written agreement from the rights holder.
--
-- QKC1 encoder in VHDL-2008, clocked; the same machine as rtl/qkc/qkc_encoder.v:
-- context memory with FNV-1a hash and exact key compare, the parallel stage
-- qkc_datapath, a 32-bit binary arithmetic coder. Emits the MODELLED body of
-- tools/qikvrt_codec.py byte for byte.
library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;
use work.qkc_pkg.all;

entity qkc_encoder is
    generic (
        K          : positive := 4;
        CAPW       : positive := 18;
        LOG_HEX    : string := "qkc_log.hex";
        SQUASH_HEX : string := "qkc_squash.hex");
    port (
        clk, rst   : in  std_logic;
        limit      : in  unsigned(15 downto 0);
        in_valid   : in  std_logic;
        in_byte    : in  unsigned(7 downto 0);
        in_ready   : out std_logic;
        finish     : in  std_logic;
        out_valid  : out std_logic;
        out_byte   : out unsigned(7 downto 0);
        done       : out std_logic;
        overflow   : out std_logic);
end entity;

architecture rtl of qkc_encoder is
    constant CAP : natural := 2 ** CAPW;
    constant KW  : natural := 5 + 8 + 8 * K;
    type state_t is (S_IDLE, S_HASH, S_PROBE, S_LOAD, S_CODE, S_SHIFT, S_FLUSH, S_DONE);
    type key_mem_t is array (0 to CAP - 1) of unsigned(KW - 1 downto 0);
    type u16_mem_t is array (0 to CAP - 1) of unsigned(15 downto 0);
    type s12_mem_t is array (0 to CAP - 1) of signed(11 downto 0);
    type bit_mem_t is array (0 to CAP - 1) of std_logic;
    type path_t is array (0 to K) of natural range 0 to CAP - 1;
    type hist_t is array (0 to K - 1) of unsigned(7 downto 0);

    signal n0_r, n1_r : unsigned(16 * (K + 1) - 1 downto 0) := (others => '0');
    signal n0_n, n1_n : unsigned(16 * (K + 1) - 1 downto 0);
    signal lb_r : signed(12 * (K + 1) - 1 downto 0) := (others => '0');
    signal lb_n : signed(12 * (K + 1) - 1 downto 0);
    signal p : unsigned(15 downto 0);
    signal bit_cur : std_logic;
    signal byte_r : unsigned(7 downto 0) := (others => '0');
    signal bitpos : natural range 0 to 7 := 7;
begin
    bit_cur <= byte_r(bitpos);

    dp : entity work.qkc_datapath
        generic map (K => K, LOG_HEX => LOG_HEX, SQUASH_HEX => SQUASH_HEX)
        port map (n0_in => n0_r, n1_in => n1_r, lb_in => lb_r, limit => limit, bit_in => bit_cur,
                  p => p, n0_out => n0_n, n1_out => n1_n, lb_out => lb_n);

    process (clk)
        variable used : bit_mem_t;
        variable keym : key_mem_t;
        variable n0m, n1m : u16_mem_t;
        variable lbm : s12_mem_t;
        variable count : natural;
        variable state : state_t := S_IDLE;
        variable node : natural range 0 to 511 := 1;
        variable hist : hist_t;
        variable hlen : natural range 0 to K := 0;
        variable kk : natural range 0 to K := 0;
        variable idx : natural range 0 to CAP - 1 := 0;
        variable path : path_t;
        variable x1, x2, rng, xmid : unsigned(31 downto 0);
        variable h : unsigned(31 downto 0);
        variable key : unsigned(KW - 1 downto 0);
        variable flushn : natural range 0 to 4;
        variable back : integer;
        variable nb : unsigned(7 downto 0);

        -- key of order o at the current node: last o bytes, zero-padded left
        impure function key_of(o : natural) return unsigned is
            variable ctx : unsigned(8 * K - 1 downto 0) := (others => '0');
            variable b : integer;
        begin
            for i in 0 to K - 1 loop
                b := o - 1 - i;
                if i < o and b < hlen then
                    ctx(8 * i + 7 downto 8 * i) := hist(hlen - 1 - b);
                end if;
            end loop;
            return to_unsigned(o, 5) & to_unsigned(node mod 256, 8) & ctx;
        end function;

        -- FNV-1a over (order, node, o context bytes), as cell_hash in src/qkc.c
        impure function hash_of(o : natural; kv : unsigned(KW - 1 downto 0)) return unsigned is
            variable hv : unsigned(31 downto 0) := x"811C9DC5";
            variable prime : unsigned(31 downto 0) := to_unsigned(16777619, 32);
            variable wide : unsigned(63 downto 0);
        begin
            wide := (hv xor to_unsigned(o, 32)) * prime; hv := wide(31 downto 0);
            wide := (hv xor to_unsigned(node mod 256, 32)) * prime; hv := wide(31 downto 0);
            for i in 0 to K - 1 loop
                if i < o then
                    wide := (hv xor resize(kv(8 * i + 7 downto 8 * i), 32)) * prime;
                    hv := wide(31 downto 0);
                end if;
            end loop;
            return hv;
        end function;
    begin
        if rising_edge(clk) then
            out_valid <= '0';
            if rst = '1' then
                state := S_IDLE; in_ready <= '1'; done <= '0'; overflow <= '0';
                node := 1; hlen := 0; count := 0;
                x1 := (others => '0'); x2 := (others => '1');
                for j in 0 to CAP - 1 loop used(j) := '0'; end loop;
            else
                case state is
                when S_IDLE =>
                    if in_valid = '1' then
                        byte_r <= in_byte; bitpos <= 7; kk := 0;
                        in_ready <= '0'; state := S_HASH;
                    elsif finish = '1' then
                        in_ready <= '0'; flushn := 4; state := S_FLUSH;
                    end if;
                when S_HASH =>
                    key := key_of(kk);
                    h := hash_of(kk, key);
                    idx := to_integer(h(CAPW - 1 downto 0));
                    state := S_PROBE;
                when S_PROBE =>
                    key := key_of(kk);
                    if used(idx) = '0' or keym(idx) = key then
                        if used(idx) = '0' then
                            if count = CAP / 2 then overflow <= '1'; state := S_DONE; end if;
                            used(idx) := '1'; keym(idx) := key;
                            n0m(idx) := (others => '0'); n1m(idx) := (others => '0');
                            lbm(idx) := (others => '0'); count := count + 1;
                        end if;
                        path(kk) := idx;
                        if state /= S_DONE then
                            if kk = K then state := S_LOAD; else kk := kk + 1; state := S_HASH; end if;
                        end if;
                    else
                        idx := (idx + 1) mod CAP;
                    end if;
                when S_LOAD =>
                    for j in 0 to K loop
                        n0_r(16 * j + 15 downto 16 * j) <= n0m(path(j));
                        n1_r(16 * j + 15 downto 16 * j) <= n1m(path(j));
                        lb_r(12 * j + 11 downto 12 * j) <= lbm(path(j));
                    end loop;
                    state := S_CODE;
                when S_CODE =>
                    rng := x2 - x1;
                    xmid := x1 + resize(rng(31 downto 16) * p, 32)
                               + resize(shift_right(resize(rng(15 downto 0) * p, 32), 16), 32);
                    if bit_cur = '1' then x2 := xmid; else x1 := xmid + 1; end if;
                    for j in 0 to K loop
                        n0m(path(j)) := n0_n(16 * j + 15 downto 16 * j);
                        n1m(path(j)) := n1_n(16 * j + 15 downto 16 * j);
                        lbm(path(j)) := lb_n(12 * j + 11 downto 12 * j);
                    end loop;
                    state := S_SHIFT;
                when S_SHIFT =>
                    if (x1(31 downto 24) xor x2(31 downto 24)) = 0 then
                        out_valid <= '1'; out_byte <= x2(31 downto 24);
                        x1 := shift_left(x1, 8); x2 := shift_left(x2, 8) or to_unsigned(255, 32);
                    elsif node >= 128 then                  -- eighth bit of the byte
                        nb := to_unsigned(node mod 128, 7) & bit_cur;
                        if hlen = K then
                            for j in 0 to K - 2 loop hist(j) := hist(j + 1); end loop;
                            hist(K - 1) := nb;
                        else
                            hist(hlen) := nb; hlen := hlen + 1;
                        end if;
                        node := 1; in_ready <= '1'; state := S_IDLE;
                    else
                        if bit_cur = '1' then node := node * 2 + 1; else node := node * 2; end if;
                        bitpos <= bitpos - 1; kk := 0; state := S_HASH;
                    end if;
                when S_FLUSH =>
                    if flushn = 0 then done <= '1'; state := S_DONE;
                    else
                        out_valid <= '1'; out_byte <= x1(31 downto 24);
                        x1 := shift_left(x1, 8); flushn := flushn - 1;
                    end if;
                when S_DONE => null;
                end case;
            end if;
        end if;
    end process;
end architecture;
