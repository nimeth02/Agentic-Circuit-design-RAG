library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;
use std.textio.all;

entity timing_recovery_tb is
end entity timing_recovery_tb;

architecture sim of timing_recovery_tb is
  signal aclk          : std_logic := '0';
  signal aresetn       : std_logic := '0';
  signal s_axis_tvalid : std_logic := '0';
  signal s_axis_tready : std_logic;
  signal s_axis_tdata  : std_logic_vector(23 downto 0) := (others => '0');
  signal m_axis_tvalid : std_logic;
  signal m_axis_tdata  : std_logic_vector(23 downto 0);
  signal m_axis_tuser  : std_logic_vector(7 downto 0);
  signal done          : boolean := false;
  constant clk_period  : time := 10 ns;
  file in_file  : text;
  file out_file : text;
begin
  dut: entity work.timing_recovery
    port map (aclk          => aclk,
              aresetn       => aresetn,
              s_axis_tvalid => s_axis_tvalid,
              s_axis_tready => s_axis_tready,
              s_axis_tdata  => s_axis_tdata,
              m_axis_tvalid => m_axis_tvalid,
              m_axis_tdata  => m_axis_tdata,
              m_axis_tuser  => m_axis_tuser);

  aclk <= not aclk after clk_period / 2 when not done else '0';

  stimulus : process
    variable li, lo     : line;
    variable fin, fout  : file_open_status;
    variable v_cycle, v_aclk, v_aresetn, v_s_axis_tvalid : integer;
    variable v_s_axis_tdata : std_logic_vector(23 downto 0);
    variable v_cycle_out, v_s_axis_tready, v_m_axis_tvalid : integer;
    variable v_m_axis_tdata : std_logic_vector(23 downto 0);
    variable v_m_axis_tuser : std_logic_vector(7 downto 0);
    type tdata_array is array (0 to 1023) of std_logic_vector(23 downto 0);
    type tuser_array is array (0 to 1023) of std_logic_vector(7 downto 0);
    variable exp_tdata : tdata_array;
    variable exp_tuser : tuser_array;
    variable n_exp, k_exp : integer := 0;
    variable dut_s_axis_tready, dut_m_axis_tvalid : std_logic;
    variable dut_m_axis_tdata : std_logic_vector(23 downto 0);
    variable dut_m_axis_tuser : std_logic_vector(7 downto 0);
    variable hold_count : integer := 0;
    variable errors     : integer := 0;
    variable got_i, got_q, exp_i, exp_q, got_mu, exp_mu, d_mu : integer;
    constant SETTLE_BEATS : integer := 64;
    constant TOL_SYM : integer := 4;
    constant TOL_MU : integer := 16;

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

    procedure next_edge is
    begin
      wait until rising_edge(aclk);
      dut_s_axis_tready := s_axis_tready;
      dut_m_axis_tvalid := m_axis_tvalid;
      dut_m_axis_tdata  := m_axis_tdata;
      dut_m_axis_tuser  := m_axis_tuser;
      wait for 1 ns;
      if dut_m_axis_tvalid = '1' then
        if k_exp >= n_exp then
          if errors < 20 then
            report "cycle " & integer'image(v_cycle) & ": unexpected output beat" severity error;
          end if;
          errors := errors + 1;
        elsif k_exp >= SETTLE_BEATS then
          got_i := to_integer(signed(dut_m_axis_tdata(23 downto 12)));
          got_q := to_integer(signed(dut_m_axis_tdata(11 downto 0)));
          exp_i := to_integer(signed(exp_tdata(k_exp)(23 downto 12)));
          exp_q := to_integer(signed(exp_tdata(k_exp)(11 downto 0)));
          if abs(got_i - exp_i) > TOL_SYM or abs(got_q - exp_q) > TOL_SYM then
            if errors < 20 then
              report "beat " & integer'image(k_exp) & " (input cycle " & integer'image(v_cycle)
                & "): m_axis_tdata expected I=" & integer'image(exp_i) & " Q=" & integer'image(exp_q)
                & " got I=" & integer'image(got_i) & " Q=" & integer'image(got_q)
                & " (tolerance " & integer'image(TOL_SYM) & ")" severity error;
            end if;
            errors := errors + 1;
          end if;
          got_mu := to_integer(unsigned(dut_m_axis_tuser));
          exp_mu := to_integer(unsigned(exp_tuser(k_exp)));
          d_mu := abs(got_mu - exp_mu);
          if d_mu > 128 then
            d_mu := 256 - d_mu;
          end if;
          if d_mu > TOL_MU then
            if errors < 20 then
              report "beat " & integer'image(k_exp) & " (input cycle " & integer'image(v_cycle)
                & "): m_axis_tuser expected " & integer'image(exp_mu)
                & " got " & integer'image(got_mu)
                & " (tolerance " & integer'image(TOL_MU) & ")" severity error;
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
      readline(out_file, lo);
      while not endfile(out_file) loop
        readline(out_file, lo); commas_to_blanks(lo);
        read(lo, v_cycle_out);
        read(lo, v_s_axis_tready);
        read(lo, v_m_axis_tvalid);
        read_wide(lo, v_m_axis_tdata);
        read_wide(lo, v_m_axis_tuser);
        if v_m_axis_tvalid = 1 and n_exp < 1024 then
          exp_tdata(n_exp) := v_m_axis_tdata;
          exp_tuser(n_exp) := v_m_axis_tuser;
          n_exp := n_exp + 1;
        end if;
      end loop;
      file_close(out_file);

      readline(in_file, li);
      while not endfile(in_file) loop
        readline(in_file, li); commas_to_blanks(li);
        read(li, v_cycle);
        read(li, v_aclk);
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

      s_axis_tvalid <= '0';
      for i in 1 to 16 loop
        next_edge;
      end loop;
      if n_exp > 0 and abs(k_exp - n_exp) > n_exp / 50 and abs(k_exp - n_exp) >= 2 then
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