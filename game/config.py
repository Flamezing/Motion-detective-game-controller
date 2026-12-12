"""All tunable numbers live here. Tweak the feel of the game without touching logic.

Angle convention (player's sword and every slime line):
    0 deg = sword tilted fully LEFT, 90 deg = upright, 180 deg = fully RIGHT.
    A sword is a line, so 0 and 180 are the same (horizontal) line.
"""

# ---------------------------------------------------------------- screen
WIDTH, HEIGHT = 1280, 720
FPS = 60

# ---------------------------------------------------------------- pose detection
# Fractions of the calibrated range (0 = neutral, 1 = the pose you calibrated)
ATTACK_ON = 0.5            # forward tilt past this -> one swing
ATTACK_RESET = 0.3         # must come back below this before the next swing
GUARD_ON = 0.4             # back tilt past this -> guard up
GUARD_OFF = 0.3            # back tilt below this -> guard down
SWING_PRE_FRACTION = 0.25  # swing angle uses only samples where forward tilt was below this
NO_DATA_WARN_S = 1.0       # show a warning when the controller is silent this long
DISCONNECT_PAUSE_S = 0.7   # in battle: auto-pause after this long without data (~3 missed lines at 5 Hz)
RESUME_COUNTDOWN_S = 3.0   # after data comes back: count down, then resume
STALL_RESTART_S = 4.0      # reader connected but silent this long -> reconnect

# ---------------------------------------------------------------- input timing profiles
# Picked automatically from the line format the controller sends.
#   latency_s       : judge this long AFTER the timer bar ends, so an input made
#                     right at the end still arrives in time (radio + filter lag)
#   perfect_window_s: perfect parry if the guard went up at most this long before judging
#   extra_window_s  : extra reaction time added to every round
#   swing_lookback_s: how far back to look for the angle before a swing
#   angle_smooth    : display smoothing (1.0 = none)
INPUT_PROFILES = {
    # new firmware "G,dY,dZ,btn" every loop (fixed 20ms loop -> ~50 Hz)
    "game": dict(label="遊戲模式韌體", latency_s=0.06, perfect_window_s=0.40,
                 extra_window_s=0.0, swing_lookback_s=0.30, angle_smooth=0.4),
    # current firmware "dX:.. dY:.. dZ:.." measured ~5 Hz (one line per ~200 ms) + ~80 ms filter lag
    "debug": dict(label="舊韌體格式（約 5 Hz，判定已放寬）", latency_s=0.25, perfect_window_s=0.50,
                  extra_window_s=0.3, swing_lookback_s=0.50, angle_smooth=1.0),
    "keyboard": dict(label="鍵盤", latency_s=0.0, perfect_window_s=0.40,
                     extra_window_s=0.0, swing_lookback_s=0.30, angle_smooth=0.4),
}

# ---------------------------------------------------------------- calibration
CAL_STEP_S = 3.0           # seconds per calibration step
CAL_SAMPLE_S = 1.2         # use the last N seconds of each step
CAL_MIN_RANGE = 15         # a pose must move the reading at least this much

# ---------------------------------------------------------------- player
PLAYER_HP = 100

# Lines the player must SWING along (slime guard lines) stay inside this range:
# near-horizontal swings are hard to do with the breadboard.
ATTACK_ANGLE_MIN, ATTACK_ANGLE_MAX = 35, 145

# Player attacks a guarding slime: (max line difference in deg, name, damage)
ATTACK_BANDS = [
    (15, "完美命中", 30),
    (25, "命中", 20),
    (50, "擦過", 8),
    (90, "被擋下", 0),
]
# Armored slime: only a near-perfect line does real damage
ARMORED_BANDS = [
    (15, "完美命中", 30),
    (25, "被硬殼彈開", 3),
    (50, "被硬殼彈開", 0),
    (90, "被擋下", 0),
]
DEFLECT_DIFF = 80          # blocked AND difference >= this -> sword bounces off
DEFLECT_PENALTY_S = 0.2    # ...and the next reaction window is this much shorter

# Slime attacks a guarding player (difference = attack line vs guard line)
PERFECT_DIFF = 75          # >= this and guard raised late enough -> perfect parry
BLOCK_DIFF = 65            # >= this -> blocked (level's block_mult of the damage, usually 0)
GLANCE_DIFF = 35           # >= this -> half damage, below -> full damage
GLANCE_MULT = 0.5

# Perfect parry -> the slime is dazed: a free combo round
STUN_S = 2.0               # length of the dazed round
STUN_MAX_SWINGS = 3        # swings allowed while dazed
STUN_COMBO_BONUS = 5       # each further hit in the combo deals +this

# Double attack: the second hit comes this soon after the first, at a different angle
DOUBLE_GAP_S = 0.8
DOUBLE_MIN_DIFF = 45

# ---------------------------------------------------------------- pacing
INTRO_S = 2.5
RESULT_S = 1.1
ROAR_S = 2.0               # boss phase change
IDLE_MIN_S, IDLE_MAX_S = 0.6, 1.2
MIN_WINDOW_S = 0.5
FEINT_BEFORE_END_S = 0.4   # feint switches the angle this long before the window ends...
FEINT_REACT_S = 0.8        # ...and after the switch you always get at least this long
HP_REGEN_BETWEEN_LEVELS = 40

# ---------------------------------------------------------------- levels
# Every level starts from LEVEL_DEFAULTS and overrides what it needs.
#   intro        : one-line hint shown when the level starts
#   window       : reaction time of an attack round (s)
#   guard_window : reaction time of a guard round (None = same as window)
#   guard_ratio  : chance a round is "slime guards" (else "slime attacks")
#   angles       : fixed angle choices for both lines, or None = random
#   script       : first rounds in a fixed order, e.g. ["guard", "attack"]
#   double       : chance an attack round is a double attack
#   guard_motion : None / "sweep" (wipes back and forth) / "track" (turns to block
#                  your sword) / "mixed" (either, per round)
#   motion_speed : deg/s for sweep / track
#   feint        : chance a round switches angle near the end
#   armored      : True -> ARMORED_BANDS for your attacks
#   block_mult   : damage you still take when you block (not perfect)
#   phases       : boss only: [(hp fraction, overrides incl. "text"), ...]
LEVEL_DEFAULTS = dict(
    intro="", hp=100, damage=15, window=1.6, guard_window=None, guard_ratio=0.5,
    angles=None, script=[], double=0.0, guard_motion=None, motion_speed=0,
    feint=0.0, armored=False, block_mult=0.0, phases=[], color=(150, 150, 150),
)

LEVELS = [
    dict(name="綠史萊姆", intro="練習攻擊與格擋吧！",
         hp=60, damage=10, window=2.0, guard_ratio=0.6, angles=[45, 90, 135],
         script=["guard", "guard", "attack", "attack"], color=(96, 200, 96)),
    dict(name="藍史萊姆", intro="注意二連擊！",
         hp=100, damage=14, window=1.6, double=0.4, color=(80, 150, 235)),
    dict(name="黃史萊姆", intro="抓準時機！",
         hp=120, damage=16, window=1.4, guard_window=2.2, guard_ratio=0.55,
         guard_motion="sweep", motion_speed=50, color=(235, 200, 60)),
    dict(name="紅史萊姆", intro="使用假動作引誘對手！",
         hp=140, damage=18, window=1.5, guard_window=1.8,
         guard_motion="track", motion_speed=60, color=(225, 85, 75)),
    dict(name="紫史萊姆", intro="注意假動作！",
         hp=150, damage=20, window=1.3, guard_ratio=0.45, feint=0.35, color=(160, 90, 220)),
    dict(name="鐵史萊姆", intro="必須要完美的攻擊與格擋！",
         hp=90, damage=30, window=2.0, armored=True, block_mult=0.3, color=(160, 170, 185)),
    dict(name="史萊姆王", intro="融合倒下的史萊姆的能力！",
         hp=260, damage=22, window=1.5, guard_window=1.8, guard_ratio=0.45, double=0.3,
         guard_motion="sweep", motion_speed=50, color=(250, 140, 200),
         phases=[
             (0.60, dict(text="史萊姆王憤怒了！",
                         window=1.2, guard_window=1.5, guard_motion="track",
                         motion_speed=60, feint=0.3)),
             (0.25, dict(text="史萊姆王陷入狂暴！",
                         window=0.9, guard_window=1.2, guard_ratio=0.3, double=0.5,
                         guard_motion="mixed", feint=0.4)),
         ]),
]