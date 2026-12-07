library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;
use std.textio.all;

entity equalizer_tb is
end entity equalizer_tb;

architecture sim of equalizer_tb is
  signal aclk          : std_logic := '0';
  signal aresetn       : std_logic := '0';
  signal s_axis_tvalid : std_logic := '0';
  signal s_axis_tready : std_logic;
  signal s_axis_tdata  : std_logic_vector(23 downto 0) := (others => '0');
  signal m_axis_tvalid : std_logic;
  signal m_axis_tdata  : std_logic_vector(23 downto 0);
  signal done          : boolean := false;
  constant clk_period  : time := 10 ns;                 -- 100 MHz
  file in_file  : text;
  file out_file : text;
begin
  dut: entity work.equalizer
    port map (aclk          => aclk,
              aresetn       => aresetn,
              s_axis_tvalid => s_axis_tvalid,
              s_axis_tready => s_axis_tready,
              s_axis_tdata  => s_axis_tdata,
              m_axis_tvalid => m_axis_tvalid,
              m_axis_tdata  => m_axis_tdata);

  aclk <= not aclk after clk_period / 2 when not done else '0';

  stimulus : process
    variable li, lo     : line;
    variable fin, fout  : file_open_status;
    -- inputs file columns: cycle, aclk, aresetn, s_axis_tvalid, s_axis_tdata
    variable v_cycle, v_aclk, v_aresetn, v_s_axis_tvalid : integer;
    variable v_s_axis_tdata : std_logic_vector(23 downto 0);
    -- outputs file columns: cycle, s_axis_tready, m_axis_tvalid, m_axis_tdata
    variable v_cycle_out, v_s_axis_tready, v_m_axis_tvalid : integer;
    variable v_m_axis_tdata : std_logic_vector(23 downto 0);
    -- expected beats: one array per payload column (only m_axis_tdata here)
    type tdata_array is array (0 to 1023) of std_logic_vector(23 downto 0);
    variable exp_tdata : tdata_array;
    variable n_exp, k_exp : integer := 0;
    -- DUT outputs copied AT the edge (before-the-edge values)
    variable dut_s_axis_tready : std_logic;
    variable dut_m_axis_tvalid : std_logic;
    variable dut_m_axis_tdata  : std_logic_vector(23 downto 0);
    variable hold_count : integer := 0;
    variable errors     : integer := 0;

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

    -- ONE rising edge: copy the DUT's outputs at the edge, then check the beat
    -- consumed at this edge (if any) against the next expected beat.
    procedure next_edge is
    begin
      wait until rising_edge(aclk);
      dut_s_axis_tready := s_axis_tready;
      dut_m_axis_tvalid := m_axis_tvalid;
      dut_m_axis_tdata  := m_axis_tdata;
      wait for 1 ns;
      if dut_m_axis_tvalid = '1' then                -- no m_axis_tready port: every such edge is a beat
        if k_exp >= n_exp then
          if errors < 20 then
            report "cycle " & integer'image(v_cycle) & ": unexpected output beat" severity error;
          end if;
          errors := errors + 1;
        else
          if dut_m_axis_tdata /= exp_tdata(k_exp) then
            if errors < 20 then
              report "beat " & integer'image(k_exp) & " (input cycle " & integer'image(v_cycle)
                & "): m_axis_tdata expected " & integer'image(to_integer(unsigned(exp_tdata(k_exp))))
                & " got " & integer'image(to_integer(unsigned(dut_m_axis_tdata))) severity error;
            end if;
            errors := errors + 1;
          end if;
        end if;
        k_exp := k_exp + 1;
      end if;
    end procedure;

  begin
    file_open(fin,  in_file,  "test_vectors_in.csv",  read_mode);
    file_open(fout, out_file, "test_vectors_out.csv", read_mode);
    if fin /= open_ok or fout /= open_ok then
      report "cannot open test_vectors_in.csv / test_vectors_out.csv" severity error;
      errors := errors + 1;
    else
      -- pass 1: read EVERY outputs row, every column; the rows with
      -- m_axis_tvalid = 1 are the expected beats, in order
      readline(out_file, lo);                        -- header
      while not endfile(out_file) loop
        readline(out_file, lo); commas_to_blanks(lo);
        read(lo, v_cycle_out);
        read(lo, v_s_axis_tready);
        read(lo, v_m_axis_tvalid);
        read_wide(lo, v_m_axis_tdata);
        if v_m_axis_tvalid = 1 and n_exp < 1024 then
          exp_tdata(n_exp) := v_m_axis_tdata;
          n_exp := n_exp + 1;
        end if;
      end loop;
      file_close(out_file);

      -- pass 2: replay the inputs rows; a beat row is held until the DUT
      -- accepts it, an idle row lasts exactly one edge
      readline(in_file, li);                         -- header
      while not endfile(in_file) loop
        readline(in_file, li); commas_to_blanks(li);
        read(li, v_cycle);
        read(li, v_aclk);                            -- read and ignored: the clock process makes the clock
        read(li, v_aresetn);
        read(li, v_s_axis_tvalid);
        read_wide(li, v_s_axis_tdata);
        if v_aresetn = 1 then aresetn <= '1'; else aresetn <= '0'; end if;
        if v_s_axis_tvalid = 1 then s_axis_tvalid <= '1'; else s_axis_tvalid <= '0'; end if;
        s_axis_tdata <= v_s_axis_tdata;
        hold_count := 0;
        loop
          next_edge;
          if v_s_axis_tvalid = 0 or dut_s_axis_tready = '1' then exit; end if;
          hold_count := hold_count + 1;
          if hold_count >= 64 then
            if errors < 20 then
              report "cycle " & integer'image(v_cycle) & ": s_axis_tready never rose (deadlock)" severity error;
            end if;
            errors := errors + 1;
            exit;
          end if;
        end loop;
      end loop;
      file_close(in_file);

      -- drain: 16 more edges with no input beat, then count what never came
      s_axis_tvalid <= '0';
      for i in 1 to 16 loop
        next_edge;
      end loop;
      if k_exp < n_exp then
        report "missing output beats: expected " & integer'image(n_exp)
          & " got " & integer'image(k_exp) severity error;
        errors := errors + 1;
      end if;
    end if;

    report "mismatches: " & integer'image(errors) severity note;
    if errors = 0 then
      report "SIMULATION PASSED" severity note;
    else
      report "SIMULATION FAILED" severity note;
    end if;
    done <= true;
    wait;
  end process;
end architecture sim;
