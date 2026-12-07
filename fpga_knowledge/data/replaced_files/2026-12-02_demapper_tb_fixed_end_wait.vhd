library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;
use std.textio.all;

entity llr_demap16_tb is
end entity llr_demap16_tb;

architecture sim of llr_demap16_tb is
  signal aclk        : std_logic := '0';
  signal aresetn     : std_logic := '0';
  signal s_axis_tvalid : std_logic := '0';
  signal s_axis_tready : std_logic := '0';
  signal s_axis_tdata  : std_logic_vector(31 downto 0) := (others => '0');
  signal m_axis_tvalid : std_logic := '0';
  signal m_axis_tready : std_logic := '0';
  signal m_axis_tdata  : std_logic_vector(23 downto 0) := (others => '0');
  signal done          : boolean := false;
  constant clk_period  : time := 10 ns;
  file in_file  : text;
  file out_file : text;
begin

  dut: entity work.llr_demap16
    port map (
      aclk        => aclk,
      aresetn     => aresetn,
      s_axis_tvalid => s_axis_tvalid,
      s_axis_tready => s_axis_tready,
      s_axis_tdata  => s_axis_tdata,
      m_axis_tvalid => m_axis_tvalid,
      m_axis_tready => m_axis_tready,
      m_axis_tdata  => m_axis_tdata
    );

  aclk <= not aclk after clk_period / 2 when not done else '0';

  stimulus : process
    variable li, lo  : line;
    variable fin, fout : file_open_status;
    variable v_cycle, v_cycle_out : integer;
    variable v_aclk, v_aresetn, v_s_axis_tvalid, v_m_axis_tready : integer;
    variable v_s_axis_tdata : std_logic_vector(31 downto 0);
    variable v_s_axis_tready, v_m_axis_tvalid : integer;
    variable v_m_axis_tdata : std_logic_vector(23 downto 0);
    variable errors  : integer := 0;
    variable cur_s_axis_tvalid : integer := 0;
    variable cur_aresetn : integer := 0;
    variable cur_m_axis_tready : integer := 0;
    variable cur_s_axis_tdata : std_logic_vector(31 downto 0) := (others => '0');
    variable hold_edges : integer := 0;
    variable dut_s_axis_tready : std_logic := '0';
    variable dut_m_axis_tvalid : std_logic := '0';
    variable dut_m_axis_tready : std_logic := '0';
    variable dut_m_axis_tdata : std_logic_vector(23 downto 0) := (others => '0');
    variable prev_m_axis_tdata : std_logic_vector(23 downto 0) := (others => '0');
    variable m_axis_tdata_stable : boolean := true;
    variable drain_edges : integer := 0;
    variable i : integer;
    type beat_array is array (0 to 1023) of std_logic_vector(23 downto 0);
    variable exp_beats : beat_array;
    variable n_exp, k_exp : integer := 0;
    variable beat_input_cycle : integer := 0;
    procedure commas_to_blanks(l : inout line) is
    begin
      for i in l.all'range loop
        if l.all(i) = ',' or l.all(i) = CR then
          l.all(i) := ' ';
        end if;
      end loop;
    end procedure;
    procedure read_wide(l : inout line; v : out std_logic_vector) is
      variable c   : character;
      variable ok  : boolean;
      variable acc : unsigned(v'length - 1 downto 0) := (others => '0');
    begin
      loop
        read(l, c, ok);
        exit when not ok or c /= ' ';
      end loop;
      while ok and c >= '0' and c <= '9' loop
        acc := resize(acc * 10, acc'length) + to_unsigned(character'pos(c) - character'pos('0'), acc'length);
        read(l, c, ok);
      end loop;
      v := std_logic_vector(acc);
    end procedure;
  begin
    file_open(fin,  in_file,  "test_vectors_in.csv",  read_mode);
    file_open(fout, out_file, "test_vectors_out.csv", read_mode);
    if fin /= open_ok or fout /= open_ok then
      report "cannot open test_vectors_in.csv / test_vectors_out.csv" severity error;
      errors := errors + 1;
    else
      readline(in_file, li);
      readline(out_file, lo);
      -- Pass 1: read ALL outputs rows, keep rows with m_axis_tvalid = 1 as expected beats
      while not endfile(out_file) loop
        readline(out_file, lo); commas_to_blanks(lo);
        read(lo, v_cycle_out); read(lo, v_s_axis_tready); read(lo, v_m_axis_tvalid); read_wide(lo, v_m_axis_tdata);
        if v_m_axis_tvalid = 1 then
          exp_beats(n_exp) := v_m_axis_tdata;
          n_exp := n_exp + 1;
        end if;
      end loop;
      file_close(out_file);
      -- Pass 2: replay inputs; check every accepted output beat against exp_beats(k_exp)
      while not endfile(in_file) loop
        readline(in_file, li); commas_to_blanks(li);
        read(li, v_cycle); read(li, v_aclk); read(li, v_aresetn); read(li, v_s_axis_tvalid); read_wide(li, v_s_axis_tdata); read(li, v_m_axis_tready);
        cur_aresetn := v_aresetn;
        cur_s_axis_tvalid := v_s_axis_tvalid;
        cur_m_axis_tready := v_m_axis_tready;
        cur_s_axis_tdata := v_s_axis_tdata;
        if cur_aresetn = 1 then aresetn <= '1'; else aresetn <= '0'; end if;
        if cur_s_axis_tvalid = 1 then s_axis_tvalid <= '1'; else s_axis_tvalid <= '0'; end if;
        if cur_m_axis_tready = 1 then m_axis_tready <= '1'; else m_axis_tready <= '0'; end if;
        s_axis_tdata <= cur_s_axis_tdata;
        hold_edges := 0;
        loop
          wait until rising_edge(aclk);
          dut_s_axis_tready := s_axis_tready;
          dut_m_axis_tvalid := m_axis_tvalid;
          dut_m_axis_tready := m_axis_tready;
          dut_m_axis_tdata := m_axis_tdata;
          wait for 1 ns;
          -- Check output beat consumed at this edge
          if dut_m_axis_tvalid = '1' and dut_m_axis_tready = '1' then
            if k_exp >= n_exp then
              report "unexpected output beat at cycle " & integer'image(v_cycle) severity error;
              errors := errors + 1;
            elsif dut_m_axis_tdata /= exp_beats(k_exp) then
              report "beat " & integer'image(k_exp) & " (input cycle " & integer'image(v_cycle) & "): m_axis_tdata expected hi="
                & integer'image(to_integer(unsigned(exp_beats(k_exp)(23 downto 12)))) & " lo="
                & integer'image(to_integer(unsigned(exp_beats(k_exp)(11 downto 0)))) & " got hi="
                & integer'image(to_integer(unsigned(dut_m_axis_tdata(23 downto 12)))) & " lo="
                & integer'image(to_integer(unsigned(dut_m_axis_tdata(11 downto 0)))) severity error;
              errors := errors + 1;
            end if;
            k_exp := k_exp + 1;
          end if;
          -- Check m_axis_tdata stability when stalled
          if dut_m_axis_tvalid = '1' and dut_m_axis_tready = '0' then
            if m_axis_tdata_stable and dut_m_axis_tdata /= prev_m_axis_tdata then
              report "cycle " & integer'image(v_cycle) & ": m_axis_tdata changed while stalled" severity error;
              errors := errors + 1;
            end if;
            prev_m_axis_tdata := dut_m_axis_tdata;
            m_axis_tdata_stable := true;
          else
            m_axis_tdata_stable := false;
          end if;
          -- Exit hold loop: idle row or beat accepted
          if cur_s_axis_tvalid = 0 or dut_s_axis_tready = '1' then
            exit;
          end if;
          hold_edges := hold_edges + 1;
          if hold_edges >= 64 then
            report "cycle " & integer'image(v_cycle) & ": s_axis_tready never rose (deadlock)" severity error;
            errors := errors + 1;
            exit;
          end if;
        end loop;
      end loop;
      file_close(in_file);
      -- Drain pipeline: 16 more cycles with s_axis_tvalid = '0', m_axis_tready = '1'
      s_axis_tvalid <= '0';
      m_axis_tready <= '1';
      drain_edges := 0;
      while drain_edges < 16 loop
        wait until rising_edge(aclk);
        dut_m_axis_tvalid := m_axis_tvalid;
        dut_m_axis_tready := m_axis_tready;
        dut_m_axis_tdata := m_axis_tdata;
        wait for 1 ns;
        if dut_m_axis_tvalid = '1' and dut_m_axis_tready = '1' then
          if k_exp >= n_exp then
            report "unexpected output beat during drain" severity error;
            errors := errors + 1;
          elsif dut_m_axis_tdata /= exp_beats(k_exp) then
            report "beat " & integer'image(k_exp) & " (drain): m_axis_tdata expected hi="
              & integer'image(to_integer(unsigned(exp_beats(k_exp)(23 downto 12)))) & " lo="
              & integer'image(to_integer(unsigned(exp_beats(k_exp)(11 downto 0)))) & " got hi="
              & integer'image(to_integer(unsigned(dut_m_axis_tdata(23 downto 12)))) & " lo="
              & integer'image(to_integer(unsigned(dut_m_axis_tdata(11 downto 0)))) severity error;
            errors := errors + 1;
          end if;
          k_exp := k_exp + 1;
        end if;
        drain_edges := drain_edges + 1;
      end loop;
      -- Check for missing beats
      if k_exp < n_exp then
        report "missing output beats: expected " & integer'image(n_exp) & " got " & integer'image(k_exp) severity error;
        errors := errors + 1;
      end if;
    end if;
    if errors = 0 then
      report "SIMULATION PASSED" severity note;
    else
      report "SIMULATION FAILED" severity note;
    end if;
    done <= true;
    wait;
  end process;
end architecture sim;