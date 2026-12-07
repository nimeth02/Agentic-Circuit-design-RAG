library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;

entity preamble_cfo_estimator is
  port (
    clk           : in  std_logic;
    rst_n         : in  std_logic;
    s_axis_tvalid : in  std_logic;
    s_axis_tready : out std_logic;
    s_axis_tdata  : in  std_logic_vector(31 downto 0);
    s_axis_tlast  : in  std_logic;
    m_axis_tvalid : out std_logic;
    m_axis_tready : in  std_logic;
    m_axis_tdata  : out std_logic_vector(15 downto 0);
    m_axis_tlast  : out std_logic
  );
end entity preamble_cfo_estimator;

architecture rtl of preamble_cfo_estimator is
  constant ANG_IN_W : integer := 40;     -- width of the two numbers whose angle is wanted (the correlation sums)

  -- ===== ANGLE PART: declarations (copy unchanged) =====
  constant ANG_STEPS   : integer := 30;                 -- angle steps, one per clock tick
  constant ANG_TICKS   : integer := ANG_STEPS + 1;      -- ticks from ang_start until ang_out is final
  constant ANG_F       : integer := 30;                 -- ang_out = angle in radians * 2**ANG_F
  constant ANG_ZW      : integer := 34;                 -- width of ang_out (-pi .. pi needs 33 bits)
  constant ANG_W       : integer := ((ANG_IN_W + 3) + 44 + abs((ANG_IN_W + 3) - 44)) / 2;  -- larger of ANG_IN_W + 3 and 44
  constant ANG_HALF_PI : integer := 1686629713;         -- pi/2 * 2**30
  type ang_table_t is array (0 to ANG_STEPS-1) of integer;
  constant ANG_ATAN    : ang_table_t := (843314857, 497837829, 263043837, 133525159, 67021687, 33543516,
                                         16775851, 8388437, 4194283, 2097149, 1048576, 524288,
                                         262144, 131072, 65536, 32768, 16384, 8192,
                                         4096, 2048, 1024, 512, 256, 128,
                                         64, 32, 16, 8, 4, 2);   -- atan(2**-k) * 2**30
  signal ang_in_x  : signed(ANG_IN_W-1 downto 0);       -- x of atan2(y, x), driven by the design
  signal ang_in_y  : signed(ANG_IN_W-1 downto 0);       -- y of atan2(y, x), driven by the design
  signal ang_start : std_logic;                         -- '1' for one tick: take ang_in_x and ang_in_y
  signal ang_out   : signed(ANG_ZW-1 downto 0);         -- atan2(y, x) * 2**ANG_F, final ANG_TICKS ticks after ang_start
  signal ang_x     : signed(ANG_W-1 downto 0);          -- written only by p_angle
  signal ang_y     : signed(ANG_W-1 downto 0);
  signal ang_z     : signed(ANG_ZW-1 downto 0);
  signal ang_step  : integer range 0 to ANG_STEPS;
  -- ===== ANGLE PART END =====

  constant N_IN       : integer := 32;               -- inputs per frame
  constant WORK_TICKS : integer := ANG_TICKS + 1;    -- the angle, then one tick to scale it
  constant N_OUT      : integer := 1;                -- outputs per frame
  alias frame_clk : std_logic is clk;                -- the clock port of THIS entity

  -- ===== FRAME PART: declarations (copy unchanged) =====
  type phase_t is (S_RECV, S_WORK, S_SEND);
  signal phase      : phase_t;                          -- written only by p_frame
  signal in_cnt     : integer range 0 to N_IN-1;        -- number of the input taken on this tick
  signal work_cnt   : integer range 0 to WORK_TICKS-1;  -- number of the work tick
  signal out_cnt    : integer range 0 to N_OUT-1;       -- number of the output on m_axis_tdata
  signal take       : std_logic;                        -- '1': input in_cnt is taken on this tick
  signal sent       : std_logic;                        -- '1': output out_cnt is sent on this tick
  signal s_tready_i : std_logic;
  signal m_tvalid_i : std_logic;
  signal m_tlast_i  : std_logic;
  signal reset_i    : std_logic;                        -- '1' while the restart button is pressed
  signal out_ready  : std_logic;                        -- m_axis_tready, or '1' without one
  -- ===== FRAME PART END =====

  -- maths: correlation of the two preamble halves, CFO = theta / (2*pi*16) in Q1.15
  constant H         : integer := 16;                -- half frame
  constant CFO_K     : integer := 341782638;         -- 2**15 / (32*pi) * 2**CFO_KF
  constant CFO_KF    : integer := 20;
  constant CFO_K_W   : integer := 32;                -- width of CFO_K
  constant ANG_OUT_W : integer := ANG_ZW;            -- width of ang_out
  type half_t is array (0 to H-1) of signed(15 downto 0);
  signal mem_i, mem_q : half_t;                      -- first half of the frame; written only by p_math
  signal acc_r, acc_i : signed(ANG_IN_W-1 downto 0); -- correlation sums
  signal cfo_r        : signed(15 downto 0);         -- the answer of the frame
begin
  reset_i       <= not rst_n;       -- active-low restart button
  out_ready     <= m_axis_tready;
  s_axis_tready <= s_tready_i;
  m_axis_tvalid <= m_tvalid_i;
  m_axis_tlast  <= m_tlast_i;

  -- ===== FRAME PART: control (copy unchanged) =====
  s_tready_i <= '1' when phase = S_RECV else '0';
  m_tvalid_i <= '1' when phase = S_SEND else '0';
  m_tlast_i  <= '1' when phase = S_SEND and out_cnt = N_OUT-1 else '0';
  take       <= s_axis_tvalid and s_tready_i;
  sent       <= m_tvalid_i and out_ready;

  p_frame : process (frame_clk)                         -- the only writer of phase and the counters
  begin
    if rising_edge(frame_clk) then
      if reset_i = '1' then
        phase    <= S_RECV;
        in_cnt   <= 0;
        work_cnt <= 0;
        out_cnt  <= 0;
      else
        case phase is
          when S_RECV =>
            if take = '1' then
              if in_cnt = N_IN-1 then
                in_cnt <= 0;
                phase  <= S_WORK;
              else
                in_cnt <= in_cnt + 1;
              end if;
            end if;
          when S_WORK =>
            if work_cnt = WORK_TICKS-1 then
              work_cnt <= 0;
              phase    <= S_SEND;
            else
              work_cnt <= work_cnt + 1;
            end if;
          when S_SEND =>
            if sent = '1' then
              if out_cnt = N_OUT-1 then
                out_cnt <= 0;
                phase   <= S_RECV;
              else
                out_cnt <= out_cnt + 1;
              end if;
            end if;
        end case;
      end if;
    end if;
  end process p_frame;
  -- ===== FRAME PART END =====

  ang_in_x  <= acc_r;                                              -- x of atan2(y, x): the real sum
  ang_in_y  <= acc_i;                                              -- y of atan2(y, x): the imaginary sum
  ang_start <= '1' when phase = S_WORK and work_cnt = 0 else '0';  -- the sums are final on work tick 0

  -- ===== ANGLE PART: process (copy unchanged) =====
  p_angle : process (frame_clk)                         -- the only writer of ang_x, ang_y, ang_z, ang_step
    variable vx, vy : signed(ANG_W-1 downto 0);
    variable vz     : signed(ANG_ZW-1 downto 0);
    variable s      : integer range 0 to 32;
  begin
    if rising_edge(frame_clk) then
      if reset_i = '1' then
        ang_x    <= (others => '0');
        ang_y    <= (others => '0');
        ang_z    <= (others => '0');
        ang_step <= ANG_STEPS;
      elsif ang_start = '1' then
        vx := resize(ang_in_x, ANG_W);
        vy := resize(ang_in_y, ANG_W);
        vz := (others => '0');
        if ang_in_x = 0 and ang_in_y = 0 then           -- atan2(0, 0) = 0
          vx := to_signed(1, ANG_W);
        end if;
        if vx < 0 then                                  -- turn into the right half: x >= 0
          vx := -vx;
          vy := -vy;
          if ang_in_y < 0 then
            vz := -shift_left(to_signed(ANG_HALF_PI, ANG_ZW), 1);   -- -pi
          else
            vz := shift_left(to_signed(ANG_HALF_PI, ANG_ZW), 1);    -- +pi
          end if;
        end if;
        for j in 5 downto 0 loop                        -- scale x and y up together: same angle, more digits
          s := 2**j;
          if s > ANG_W-3 then
            s := 0;
          end if;
          if (shift_right(vx, ANG_W-3-s) = 0 or shift_right(vx, ANG_W-3-s) = -1) and
             (shift_right(vy, ANG_W-3-s) = 0 or shift_right(vy, ANG_W-3-s) = -1) then
            vx := shift_left(vx, s);
            vy := shift_left(vy, s);
          end if;
        end loop;
        ang_x    <= vx;
        ang_y    <= vy;
        ang_z    <= vz;
        ang_step <= 0;
      elsif ang_step < ANG_STEPS then                   -- angle step ang_step: turn (x, y) until y = 0
        if ang_y >= 0 then
          ang_x <= ang_x + shift_right(ang_y, ang_step);
          ang_y <= ang_y - shift_right(ang_x, ang_step);
          ang_z <= ang_z + to_signed(ANG_ATAN(ang_step), ANG_ZW);
        else
          ang_x <= ang_x - shift_right(ang_y, ang_step);
          ang_y <= ang_y + shift_right(ang_x, ang_step);
          ang_z <= ang_z - to_signed(ANG_ATAN(ang_step), ANG_ZW);
        end if;
        ang_step <= ang_step + 1;
      end if;
    end if;
  end process p_angle;
  ang_out <= ang_z;
  -- ===== ANGLE PART END =====

  p_math : process (frame_clk)                          -- the only writer of mem_i, mem_q, acc_r, acc_i, cfo_r
    variable i1, q1, i2, q2 : signed(15 downto 0);
    variable pr, pi_v       : signed(32 downto 0);
    variable prod           : signed(ANG_OUT_W+CFO_K_W-1 downto 0);
    variable mag            : signed(ANG_OUT_W+CFO_K_W-1 downto 0);
    variable q              : signed(ANG_OUT_W+CFO_K_W-1 downto 0);
  begin
    if rising_edge(frame_clk) then
      if reset_i = '1' then
        mem_i <= (others => (others => '0'));
        mem_q <= (others => (others => '0'));
        acc_r <= (others => '0');
        acc_i <= (others => '0');
        cfo_r <= (others => '0');
      elsif phase = S_RECV and take = '1' then
        i2 := signed(s_axis_tdata(31 downto 16));
        q2 := signed(s_axis_tdata(15 downto 0));
        if in_cnt < H then
          mem_i(in_cnt) <= i2;
          mem_q(in_cnt) <= q2;
          if in_cnt = 0 then                            -- a new frame starts: clear the sums
            acc_r <= (others => '0');
            acc_i <= (others => '0');
          end if;
        else
          i1 := mem_i(in_cnt - H);
          q1 := mem_q(in_cnt - H);
          pr   := resize(i1 * i2, 33) + resize(q1 * q2, 33);   -- conj(r[n]) * r[n+16], real
          pi_v := resize(i1 * q2, 33) - resize(q1 * i2, 33);   -- imaginary
          acc_r <= acc_r + resize(pr, ANG_IN_W);
          acc_i <= acc_i + resize(pi_v, ANG_IN_W);
        end if;
      elsif phase = S_WORK and work_cnt = ANG_TICKS then   -- ang_out is final: round(theta * 2**15 / (32*pi))
        prod := ang_out * to_signed(CFO_K, CFO_K_W);
        mag  := abs(prod);
        q    := shift_right(mag + shift_left(to_signed(1, ANG_OUT_W+CFO_K_W), ANG_F+CFO_KF-1), ANG_F+CFO_KF);
        if prod >= 0 and q > 32767 then                 -- saturate (|theta| <= pi gives at most 1024)
          q := to_signed(32767, ANG_OUT_W+CFO_K_W);
        elsif prod < 0 and q > 32768 then
          q := to_signed(32768, ANG_OUT_W+CFO_K_W);
        end if;
        if prod < 0 then
          cfo_r <= resize(-q, 16);
        else
          cfo_r <= resize(q, 16);
        end if;
      end if;
    end if;
  end process p_math;

  m_axis_tdata <= std_logic_vector(cfo_r);              -- output out_cnt (only one per frame)
end architecture rtl;
