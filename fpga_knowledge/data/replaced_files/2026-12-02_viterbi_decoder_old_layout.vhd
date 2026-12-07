library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;

entity viterbi_decoder is
  port (
    aclk          : in  std_logic;
    aresetn       : in  std_logic;
    s_axis_tvalid : in  std_logic;
    s_axis_tready : out std_logic;
    s_axis_tdata  : in  std_logic_vector(1 downto 0);   -- one received pair: bit 1 = e0, bit 0 = e1
    s_axis_tlast  : in  std_logic;                      -- not used: a frame is exactly N_IN pairs, counted by in_cnt
    m_axis_tvalid : out std_logic;
    m_axis_tready : in  std_logic;
    m_axis_tdata  : out std_logic;
    m_axis_tlast  : out std_logic
  );
end entity viterbi_decoder;

architecture rtl of viterbi_decoder is
  -- THE CODE (rate 1/2, K = 3, G0 = 7, G1 = 5), from the spec's encoder equations:
  --   state = p1 p2      p1 = the input bit before this one (the MSB), p2 = the one before that
  --   input bit u        pair sent = e0 e1, with e0 = u xor p1 xor p2 and e1 = u xor p2
  --                      next state = u p1
  --   So state "a b" is reached with input bit u = a, from state "b 0" or from state "b 1":
  --     into   from  pair  |  from  pair
  --     00     00    00    |  01    11
  --     01     10    10    |  11    01
  --     10     00    11    |  01    00
  --     11     10    01    |  11    10
  --   The two states a state is reached from differ in p2 only. The survivor table keeps that
  --   ONE bit for every state of every step. The smaller state (p2 = 0) keeps a tie.
  --
  -- THE PHASES:
  --   S_RECV   takes the N_IN pairs. EVERY pair, the first one too, is one trellis step
  --            (add, compare, select for all 4 states). Left on the tick that takes pair N_IN-1.
  --   S_TRACE  walks back from state 00, TB_PER_TICK steps per tick, and writes the input bit of
  --            each step into decoded. Left on the tick that walks back over step 0.
  --   S_SEND   sends decoded(0) .. decoded(N_OUT-1). Left on the tick that sends the last one.
  --
  -- THE WRITERS:  state, in_cnt, tb_step, out_cnt : p_ctrl
  --               pm, surv, tb_state, decoded     : p_work
  --               s_tready_i, m_tvalid_i, m_tlast_i, take, sent, every port : one concurrent line each
  constant N_IN        : integer := 34;     -- pairs of one frame = trellis steps (32 info bits + 2 termination bits)
  constant N_OUT       : integer := 32;     -- decoded bits sent for one frame: the termination bits are not sent
  constant N_STATES    : integer := 4;
  constant PM_W        : integer := 7;      -- bits of one path metric
  constant PM_INF      : integer := 127;    -- "this state cannot be reached": the largest metric, never passed
  constant TB_PER_TICK : integer := 2;      -- trellis steps walked back in one clock tick

  type state_t is (S_RECV, S_TRACE, S_SEND);
  type pm_t    is array (0 to N_STATES-1) of unsigned(PM_W-1 downto 0);
  type surv_t  is array (0 to N_IN-1) of std_logic_vector(N_STATES-1 downto 0);

  -- a frame starts in state 00: only that state has metric 0
  constant PM_START : pm_t := (0 => to_unsigned(0, PM_W), others => to_unsigned(PM_INF, PM_W));

  signal state      : state_t;
  signal in_cnt     : integer range 0 to N_IN-1;      -- the trellis step the next pair is
  signal tb_step    : integer range 0 to N_IN-1;      -- the newest trellis step not walked back yet
  signal out_cnt    : integer range 0 to N_OUT-1;     -- the decoded bit on the output
  signal pm         : pm_t;                           -- pm(s): fewest differing bits of any path that ends in state s
  signal surv       : surv_t;                         -- surv(k)(s): p2 of the state that step k reached state s from
  signal tb_state   : std_logic_vector(1 downto 0);   -- where the walk back is: the state AFTER step tb_step
  signal decoded    : std_logic_vector(N_OUT-1 downto 0);
  signal take       : std_logic;                      -- a pair is taken on this tick
  signal sent       : std_logic;                      -- a decoded bit is sent on this tick
  signal s_tready_i : std_logic;
  signal m_tvalid_i : std_logic;
  signal m_tlast_i  : std_logic;

  -- the pair the encoder sends from state p1 p2 with input bit u, laid out as s_axis_tdata is
  function sent_pair(u, p1, p2 : std_logic) return std_logic_vector is
    variable pair : std_logic_vector(1 downto 0);
  begin
    pair(1) := u xor p1 xor p2;                       -- e0
    pair(0) := u xor p2;                              -- e1
    return pair;
  end function;

  -- a path metric plus the branch metric (how many of the 2 bits differ: 0, 1 or 2), held at PM_INF
  function add_branch(metric : unsigned(PM_W-1 downto 0); want, got : std_logic_vector(1 downto 0)) return unsigned is
    variable sum : unsigned(PM_W downto 0);           -- one bit wider than a metric: 127 + 2 does not wrap to 1
  begin
    sum := resize(metric, PM_W + 1);
    if want(1) /= got(1) then
      sum := sum + 1;
    end if;
    if want(0) /= got(0) then
      sum := sum + 1;
    end if;
    if sum > PM_INF then
      sum := to_unsigned(PM_INF, PM_W + 1);
    end if;
    return sum(PM_W-1 downto 0);
  end function;
begin
  s_tready_i <= '1' when state = S_RECV else '0';
  m_tvalid_i <= '1' when state = S_SEND else '0';
  m_tlast_i  <= '1' when state = S_SEND and out_cnt = N_OUT-1 else '0';
  take       <= s_axis_tvalid and s_tready_i;
  sent       <= m_tvalid_i and m_axis_tready;

  p_ctrl : process (aclk)                             -- the only writer of state and of the three counters
  begin
    if rising_edge(aclk) then
      if aresetn = '0' then
        state   <= S_RECV;
        in_cnt  <= 0;
        tb_step <= N_IN-1;
        out_cnt <= 0;
      else
        case state is
          when S_RECV =>
            if take = '1' then
              if in_cnt = N_IN-1 then                 -- the last pair of the frame is taken on this tick
                in_cnt <= 0;
                state  <= S_TRACE;
              else
                in_cnt <= in_cnt + 1;
              end if;
            end if;
          when S_TRACE =>
            if tb_step < TB_PER_TICK then             -- this tick walks back over step 0
              tb_step <= N_IN-1;
              state   <= S_SEND;
            else
              tb_step <= tb_step - TB_PER_TICK;
            end if;
          when S_SEND =>
            if sent = '1' then
              if out_cnt = N_OUT-1 then               -- the last bit of the frame is sent on this tick
                out_cnt <= 0;
                state   <= S_RECV;
              else
                out_cnt <= out_cnt + 1;
              end if;
            end if;
        end case;
      end if;
    end if;
  end process p_ctrl;

  p_work : process (aclk)                             -- the only writer of pm, surv, tb_state and decoded
    variable old     : pm_t;                           -- the metrics before this step
    variable to_st   : std_logic_vector(1 downto 0);   -- the state a branch ends in: u p1
    variable from_st : integer range 0 to N_STATES-2;  -- the state it starts in when p2 = 0; from_st + 1 when p2 = 1
    variable m0, m1  : unsigned(PM_W-1 downto 0);      -- the two candidates: through p2 = 0, through p2 = 1
    variable st      : std_logic_vector(1 downto 0);
    variable k       : integer range -TB_PER_TICK to N_IN-1;
  begin
    if rising_edge(aclk) then
      if aresetn = '0' then
        pm       <= PM_START;
        surv     <= (others => (others => '0'));
        tb_state <= "00";
        decoded  <= (others => '0');
      elsif state = S_RECV and take = '1' then
        -- one trellis step. The first pair of a frame starts from PM_START, every other pair
        -- from the metrics of the step before. All four states read the OLD metrics.
        if in_cnt = 0 then
          old := PM_START;
        else
          old := pm;
        end if;
        for s in 0 to N_STATES-1 loop
          to_st   := std_logic_vector(to_unsigned(s, 2));       -- to_st(1) = u, to_st(0) = p1
          from_st := 2 * (s mod 2);                             -- state "p1 0"
          m0 := add_branch(old(from_st),     sent_pair(to_st(1), to_st(0), '0'), s_axis_tdata);
          m1 := add_branch(old(from_st + 1), sent_pair(to_st(1), to_st(0), '1'), s_axis_tdata);
          if m1 < m0 then                                       -- a tie keeps the smaller state, p2 = 0
            pm(s)           <= m1;
            surv(in_cnt)(s) <= '1';
          else
            pm(s)           <= m0;
            surv(in_cnt)(s) <= '0';
          end if;
        end loop;
        tb_state <= "00";                                       -- a terminated frame ends in state 00
      elsif state = S_TRACE then
        -- walk back. st is the state after step k: its MSB is the input bit of step k,
        -- and the state before step k is "st(0) surv(k)(st)".
        st := tb_state;
        for j in 0 to TB_PER_TICK-1 loop
          k := tb_step - j;
          if k >= 0 then
            if k < N_OUT then                                   -- steps N_OUT .. N_IN-1 are the termination bits
              decoded(k) <= st(1);
            end if;
            st := st(0) & surv(k)(to_integer(unsigned(st)));
          end if;
        end loop;
        tb_state <= st;
      end if;
    end if;
  end process p_work;

  s_axis_tready <= s_tready_i;
  m_axis_tvalid <= m_tvalid_i;
  m_axis_tlast  <= m_tlast_i;
  m_axis_tdata  <= decoded(out_cnt);                  -- out_cnt moves only when a bit is sent: stable during a stall
end architecture rtl;
