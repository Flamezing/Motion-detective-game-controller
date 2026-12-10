"""Combat rules and slime AI. Pure logic, no pygame, so it can be unit tested.

Core rule: compare two LINES (sword vs guard).
    parallel      (difference ~0 deg)  -> the attack slides past the guard: HIT
    perpendicular (difference ~90 deg) -> the attack meets the guard flat: BLOCKED
The slime always moves first; the player reacts.

Slime guard lines (what the player swings along) always stay inside
ATTACK_ANGLE_MIN..ATTACK_ANGLE_MAX: near-horizontal swings are hard to make.
"""
from __future__ import annotations

import random
from dataclasses import dataclass

import config as C


def line_diff(a: float, b: float) -> float:
    """Angle between two lines in degrees, 0..90 (0 and 180 are the same line)."""
    d = abs(a - b) % 180.0
    return min(d, 180.0 - d)


def clamp_guard(angle: float) -> float:
    """Nearest line inside the swingable range."""
    lo, hi = C.ATTACK_ANGLE_MIN, C.ATTACK_ANGLE_MAX
    angle %= 180.0
    if lo <= angle <= hi:
        return angle
    return lo if line_diff(angle, lo) <= line_diff(angle, hi) else hi


@dataclass
class Outcome:
    title: str
    detail: str
    tone: str                   # "good" / "neutral" / "bad" (for colour)
    damage_to_slime: int = 0
    damage_to_player: int = 0
    perfect: bool = False
    deflected: bool = False     # player's sword bounced off -> next window shorter
    stunned: bool = False       # perfect parry -> slime dazed next round


def resolve_player_attack(swing_angle: float, guard_angle: float, armored: bool = False) -> Outcome:
    bands = C.ARMORED_BANDS if armored else C.ATTACK_BANDS
    d = line_diff(swing_angle, guard_angle)
    name, dmg = bands[-1][1], bands[-1][2]
    for max_d, band_name, band_dmg in bands:
        if d <= max_d:
            name, dmg = band_name, band_dmg
            break
    deflected = d >= C.DEFLECT_DIFF
    if deflected:
        name += "，劍被彈開"
    tone = "good" if dmg >= 20 else ("neutral" if dmg > 0 else "bad")
    return Outcome(name, f"夾角 {d:.0f}°", tone, damage_to_slime=dmg,
                   perfect=d <= bands[0][0], deflected=deflected)


def resolve_slime_attack(attack_angle: float, guarding: bool, guard_angle: float | None,
                         guard_held_s: float, base_damage: int,
                         perfect_window_s: float = C.INPUT_PROFILES["game"]["perfect_window_s"],
                         block_mult: float = 0.0) -> Outcome:
    if not guarding or guard_angle is None:
        return Outcome("沒有防禦", "被正面擊中", "bad", damage_to_player=base_damage)
    d = line_diff(attack_angle, guard_angle)
    detail = f"夾角 {d:.0f}°"
    if d >= C.PERFECT_DIFF and guard_held_s <= perfect_window_s:
        return Outcome("完美格擋！", detail + "，史萊姆暈眩", "good", perfect=True, stunned=True)
    if d >= C.BLOCK_DIFF:
        chip = round(base_damage * block_mult)
        if chip:
            return Outcome("擋下（重擊仍有衝擊）", detail + "，完美格擋才能完全擋住", "neutral",
                           damage_to_player=chip)
        return Outcome("擋下", detail, "good")
    if d >= C.GLANCE_DIFF:
        return Outcome("擋偏", detail, "neutral",
                       damage_to_player=round(base_damage * max(C.GLANCE_MULT, block_mult)))
    return Outcome("被突破", detail + "，盾要和攻擊線垂直", "bad", damage_to_player=base_damage)


@dataclass
class PlayerInput:
    angle: float | None = None        # current sword angle, None = no data
    guarding: bool = False
    guard_held_s: float = 0.0         # how long the guard has been up
    swing_angle: float | None = None  # set on the frame a swing happened


@dataclass
class Round:
    kind: str                  # "guard" (slime guards, you attack) / "attack" (you guard)
    angle: float
    window: float
    elapsed: float = 0.0
    stunned: bool = False      # dazed after your perfect parry: combo round
    feint_at: float | None = None
    feint_angle: float | None = None
    feinted: bool = False      # the angle already switched (for a visual cue)
    motion: str | None = None  # guard line: None / "sweep" / "track"
    motion_dir: int = 1
    double: bool = False       # this attack is followed by a second one
    followup: bool = False     # this attack IS the second one
    swings_left: int = 1
    hits: int = 0
    total_damage: int = 0

    @property
    def progress(self) -> float:
        return min(1.0, self.elapsed / self.window)


class Battle:
    """One fight against one slime.

    phase: intro -> (round -> result -> [roar] -> idle)* -> won | lost
    update() returns a list of events for effects:
        ("round", kind) ("feint",) ("slash", angle, Outcome) ("impact", Outcome) ("phase", text)
    """

    def __init__(self, level_index: int, rng: random.Random | None = None,
                 player_hp: int = C.PLAYER_HP, profile: dict | None = None):
        self.level_index = level_index
        self.base_cfg = {**C.LEVEL_DEFAULTS, **C.LEVELS[level_index]}
        self.rng = rng or random.Random()
        self.slime_max = self.slime_hp = self.base_cfg["hp"]
        self.player_hp = player_hp
        self.phase = "intro"
        self.timer = C.INTRO_S
        self.round: Round | None = None
        self.outcome: Outcome | None = None
        self.window_bonus = 0.0
        self.force_guard = False
        self.next_stunned = False
        self.script = list(self.base_cfg["script"])
        self.phase_index = 0       # boss phase (0 = first)
        self.phase_text = ""
        # input timing profile (see config.INPUT_PROFILES); may be swapped mid-fight
        self.profile = profile or C.INPUT_PROFILES["game"]

    @property
    def cfg(self) -> dict:
        cfg = dict(self.base_cfg)
        for _, overrides in self.base_cfg["phases"][:self.phase_index]:
            cfg.update(overrides)
        return cfg

    @property
    def phase_count(self) -> int:
        return len(self.base_cfg["phases"]) + 1

    # ------------------------------------------------------------ main update
    def update(self, dt: float, inp: PlayerInput) -> list:
        events: list = []
        if self.phase in ("won", "lost"):
            return events

        if self.phase in ("intro", "idle", "roar"):
            self.timer -= dt
            if self.timer <= 0:
                self._start_round()
                events.append(("round", self.round.kind))
            return events

        if self.phase == "round":
            self._update_round(dt, inp, events)
            return events

        if self.phase == "result":
            self.timer -= dt
            if self.timer <= 0:
                if self.slime_hp <= 0:
                    self.phase = "won"
                elif self.player_hp <= 0:
                    self.phase = "lost"
                elif self._next_phase_reached():
                    self.phase_index += 1
                    while self._next_phase_reached():   # one big hit can skip a phase
                        self.phase_index += 1
                    self.phase_text = self.base_cfg["phases"][self.phase_index - 1][1]["text"]
                    self.phase, self.timer = "roar", C.ROAR_S
                    events.append(("phase", self.phase_text))
                else:
                    self.phase = "idle"
                    self.timer = self.rng.uniform(C.IDLE_MIN_S, C.IDLE_MAX_S)
        return events

    def _update_round(self, dt: float, inp: PlayerInput, events: list) -> None:
        r, cfg = self.round, self.cfg
        r.elapsed += dt
        if r.feint_at is not None and r.elapsed >= r.feint_at:
            r.angle, r.feint_at, r.feinted = r.feint_angle, None, True
            r.window = max(r.window, r.elapsed + C.FEINT_REACT_S)  # time to react to the switch
            events.append(("feint",))
        # judge a little after the bar ends so late-arriving input still counts
        deadline = r.window + self.profile["latency_s"]

        if r.kind == "guard":
            self._move_guard(r, inp, dt, cfg)
            if inp.swing_angle is not None:
                out = resolve_player_attack(inp.swing_angle, r.angle, cfg["armored"])
                if r.stunned:
                    self._combo_hit(r, out)
                    events.append(("slash", inp.swing_angle, out))
                    if r.swings_left <= 0 or self.slime_hp <= 0:
                        self._finish(self._combo_summary(r))
                else:
                    events.append(("slash", inp.swing_angle, out))
                    self._finish(out)
            elif r.elapsed >= deadline:
                self._finish(self._combo_summary(r) if r.stunned
                             else Outcome("錯失機會", "時間內沒有揮劍", "neutral"))
            return

        if r.elapsed >= deadline:  # attack round: the hit lands
            out = resolve_slime_attack(r.angle, inp.guarding, inp.angle, inp.guard_held_s,
                                       cfg["damage"], self.profile["perfect_window_s"],
                                       cfg["block_mult"])
            events.append(("impact", out))
            survives = self.player_hp - out.damage_to_player > 0
            if r.double and survives and not out.stunned:
                self.player_hp -= out.damage_to_player
                self.outcome = out
                angle = (r.angle + self.rng.choice((-1, 1))
                         * self.rng.uniform(C.DOUBLE_MIN_DIFF, 90)) % 180.0
                self.round = Round("attack", angle, C.DOUBLE_GAP_S + self.profile["extra_window_s"],
                                   followup=True)
                events.append(("round", "attack"))
            else:
                self._finish(out)

    # ------------------------------------------------------------ mechanics
    def _move_guard(self, r: Round, inp: PlayerInput, dt: float, cfg: dict) -> None:
        if r.stunned or not r.motion:
            return
        lo, hi = C.ATTACK_ANGLE_MIN, C.ATTACK_ANGLE_MAX
        step = cfg["motion_speed"] * dt
        if r.motion == "sweep":            # wipe back and forth inside the range
            r.angle += r.motion_dir * step
            if r.angle > hi:
                r.angle, r.motion_dir = 2 * hi - r.angle, -1
            elif r.angle < lo:
                r.angle, r.motion_dir = 2 * lo - r.angle, 1
        elif r.motion == "track" and inp.angle is not None:
            target = clamp_guard(inp.angle + 90.0)   # block your sword, but stay swingable
            r.angle += max(-step, min(step, target - r.angle))

    def _combo_hit(self, r: Round, out: Outcome) -> None:
        if out.damage_to_slime:
            out.damage_to_slime += C.STUN_COMBO_BONUS * r.hits
            r.hits += 1
            r.total_damage += out.damage_to_slime
            self.slime_hp = max(0, self.slime_hp - out.damage_to_slime)
            if r.hits > 1:
                out.title = f"{out.title} ×{r.hits}"
        r.swings_left -= 1

    @staticmethod
    def _combo_summary(r: Round) -> Outcome:
        if r.hits:
            return Outcome(f"暈眩連斬 {r.hits} 連擊！", f"總傷害 {r.total_damage}", "good")
        return Outcome("暈眩結束", "一劍都沒打中", "neutral")

    def _next_phase_reached(self) -> bool:
        phases = self.base_cfg["phases"]
        return (self.phase_index < len(phases) and self.slime_hp > 0
                and self.slime_hp / self.slime_max <= phases[self.phase_index][0])

    def _guard_angle(self, cfg: dict) -> float:
        if cfg["angles"]:
            return clamp_guard(float(self.rng.choice(cfg["angles"])))
        return self.rng.uniform(C.ATTACK_ANGLE_MIN, C.ATTACK_ANGLE_MAX)

    def _attack_angle(self, cfg: dict) -> float:
        if cfg["angles"]:
            return float(self.rng.choice(cfg["angles"]))
        return self.rng.uniform(0, 180)

    def _start_round(self) -> None:
        cfg = self.cfg
        if self.force_guard:
            kind = "guard"
        elif self.script:
            kind = self.script.pop(0)
        else:
            kind = "guard" if self.rng.random() < cfg["guard_ratio"] else "attack"

        extra = self.profile["extra_window_s"] + self.window_bonus
        if self.next_stunned:
            r = Round("guard", self._guard_angle(cfg), C.STUN_S + self.profile["extra_window_s"],
                      stunned=True, swings_left=C.STUN_MAX_SWINGS)
        elif kind == "guard":
            base = cfg["guard_window"] or cfg["window"]
            motion = cfg["guard_motion"]
            if motion == "mixed":
                motion = self.rng.choice(("sweep", "track"))
            r = Round("guard", self._guard_angle(cfg), max(C.MIN_WINDOW_S, base + extra),
                      motion=motion, motion_dir=self.rng.choice((-1, 1)))
        else:
            r = Round("attack", self._attack_angle(cfg), max(C.MIN_WINDOW_S, cfg["window"] + extra),
                      double=self.rng.random() < cfg["double"])

        if (not r.stunned and not r.motion and cfg["feint"] and self.rng.random() < cfg["feint"]
                and r.window > C.FEINT_BEFORE_END_S + 0.2):
            r.feint_at = r.window - C.FEINT_BEFORE_END_S
            r.feint_angle = self._feint_angle(r)
        self.round = r
        self.phase = "round"
        self.window_bonus = 0.0
        self.force_guard = False
        self.next_stunned = False

    def _feint_angle(self, r: Round) -> float:
        if r.kind == "attack":
            return (r.angle + self.rng.choice((-1, 1)) * self.rng.uniform(50, 90)) % 180.0
        for _ in range(20):  # guard: a clearly different line, still swingable
            a = self.rng.uniform(C.ATTACK_ANGLE_MIN, C.ATTACK_ANGLE_MAX)
            if line_diff(a, r.angle) >= 50:
                return a
        return C.ATTACK_ANGLE_MIN if r.angle > 90 else C.ATTACK_ANGLE_MAX

    def _finish(self, out: Outcome) -> None:
        r = self.round
        self.outcome = out
        if not (r and r.stunned):  # combo hits were applied one by one already
            self.slime_hp = max(0, self.slime_hp - out.damage_to_slime)
        self.player_hp = max(0, self.player_hp - out.damage_to_player)
        if out.deflected:
            self.window_bonus -= C.DEFLECT_PENALTY_S
        if out.stunned:
            self.force_guard = True
            self.next_stunned = True
        self.phase = "result"
        self.timer = C.RESULT_S
