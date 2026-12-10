"""Run: python -m unittest discover game"""
import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import config as C  # noqa: E402
from combat import (Battle, PlayerInput, clamp_guard, line_diff,  # noqa: E402
                    resolve_player_attack, resolve_slime_attack)
from controller import DEFAULT_CALIBRATION, Calibration, PoseTracker, parse_line  # noqa: E402


class LineMath(unittest.TestCase):
    def test_line_diff(self):
        self.assertEqual(line_diff(135, 45), 90)
        self.assertEqual(line_diff(135, 135), 0)
        self.assertEqual(line_diff(0, 180), 0)      # same horizontal line
        self.assertEqual(line_diff(10, 170), 20)
        self.assertEqual(line_diff(90, 0), 90)

    def test_clamp_guard_keeps_swingable(self):
        self.assertEqual(clamp_guard(90), 90)
        self.assertEqual(clamp_guard(10), C.ATTACK_ANGLE_MIN)
        self.assertEqual(clamp_guard(175), C.ATTACK_ANGLE_MAX)
        self.assertEqual(clamp_guard(270), 90)


class Rules(unittest.TestCase):
    def test_user_example(self):
        # slime guards at 135: swinging 45 (perpendicular) is blocked, 135 (parallel) hits
        self.assertEqual(resolve_player_attack(45, 135).damage_to_slime, 0)
        self.assertTrue(resolve_player_attack(45, 135).deflected)
        self.assertEqual(resolve_player_attack(135, 135).damage_to_slime, 30)

    def test_attack_bands(self):
        self.assertEqual(resolve_player_attack(100, 120).damage_to_slime, 20)
        self.assertEqual(resolve_player_attack(100, 140).damage_to_slime, 8)
        self.assertEqual(resolve_player_attack(100, 160).damage_to_slime, 0)
        self.assertFalse(resolve_player_attack(100, 160).deflected)  # 60 deg: blocked, no bounce

    def test_looser_perfect(self):
        self.assertEqual(resolve_player_attack(100, 115).title, "完美命中")       # 15 deg
        self.assertEqual(resolve_player_attack(100, 116).title, "命中")
        debug = C.INPUT_PROFILES["debug"]["perfect_window_s"]
        self.assertTrue(resolve_slime_attack(0, True, 75, 0.45, 20, debug).stunned)   # 75 deg, 0.45 s
        self.assertFalse(resolve_slime_attack(0, True, 74, 0.1, 20, debug).stunned)
        self.assertFalse(resolve_slime_attack(0, True, 90, 0.55, 20, debug).stunned)

    def test_slime_attack(self):
        self.assertEqual(resolve_slime_attack(45, False, None, 0, 20).damage_to_player, 20)
        perfect = resolve_slime_attack(45, True, 135, 0.1, 20)
        self.assertTrue(perfect.stunned)
        self.assertEqual(perfect.damage_to_player, 0)
        early = resolve_slime_attack(45, True, 135, 1.0, 20)
        self.assertFalse(early.stunned)
        self.assertEqual(early.damage_to_player, 0)
        self.assertEqual(resolve_slime_attack(45, True, 95, 1.0, 20).damage_to_player, 10)
        self.assertEqual(resolve_slime_attack(45, True, 60, 1.0, 20).damage_to_player, 20)


class BattleFlow(unittest.TestCase):
    def step_until(self, b, cond, inp_fn, limit=20.0, dt=1 / 60):
        t, events = 0.0, []
        while not cond() and t < limit:
            events += b.update(dt, inp_fn())
            t += dt
        self.assertTrue(cond(), "condition never reached")
        return events

    def test_perfect_player_wins_level_1(self):
        b = Battle(0, rng=random.Random(1))
        swung = {"done": False}

        def ideal():
            r = b.round
            if b.phase != "round":
                swung["done"] = False
                return PlayerInput(angle=90)
            if r.kind == "guard" and not swung["done"]:
                swung["done"] = True
                return PlayerInput(angle=r.angle, swing_angle=r.angle)
            if r.kind == "attack":
                late = r.window - r.elapsed < 0.2
                return PlayerInput(angle=(r.angle + 90) % 180, guarding=late, guard_held_s=0.1)
            return PlayerInput(angle=r.angle)

        self.step_until(b, lambda: b.phase == "won", ideal, limit=120)
        self.assertEqual(b.player_hp, C.PLAYER_HP)

    def test_idle_player_loses(self):
        b = Battle(0, rng=random.Random(2))
        self.step_until(b, lambda: b.phase == "lost", lambda: PlayerInput(angle=90), limit=300)
        self.assertEqual(b.slime_hp, b.slime_max)

    def test_perfect_parry_forces_stunned_guard_round(self):
        b = Battle(0, rng=random.Random(3))
        while not (b.phase == "round" and b.round.kind == "attack"):
            b.update(1 / 60, PlayerInput(angle=90))
        a = b.round.angle
        while b.phase == "round":
            b.update(1 / 60, PlayerInput(angle=(a + 90) % 180, guarding=True, guard_held_s=0.05))
        self.assertTrue(b.outcome.stunned)
        while b.phase != "round":
            b.update(1 / 60, PlayerInput(angle=90))
        self.assertEqual(b.round.kind, "guard")
        self.assertTrue(b.round.stunned)
        self.assertAlmostEqual(b.round.window, C.STUN_S)
        self.assertEqual(b.round.swings_left, C.STUN_MAX_SWINGS)


def run_until(b, cond, inp=PlayerInput(angle=90), dt=1 / 60, limit=60.0):
    t, events = 0.0, []
    while not cond() and t < limit:
        events += b.update(dt, inp() if callable(inp) else inp)
        t += dt
    assert cond(), "condition never reached"
    return events


class Mechanics(unittest.TestCase):
    def test_level1_script(self):
        b = Battle(0, rng=random.Random(0))
        kinds = []
        for _ in range(4):
            run_until(b, lambda: b.phase == "round")
            kinds.append(b.round.kind)
            run_until(b, lambda: b.phase != "round")
        self.assertEqual(kinds, ["guard", "guard", "attack", "attack"])

    def test_guard_lines_always_swingable(self):
        for lv in range(len(C.LEVELS)):
            b = Battle(lv, rng=random.Random(lv))
            b.script = []
            for frac in (1.0, 0.5, 0.2):           # also boss phases
                b.slime_hp = int(b.slime_max * frac)
                while b._next_phase_reached():
                    b.phase_index += 1
                for _ in range(200):
                    b._start_round()
                    r = b.round
                    if r.kind == "guard":
                        self.assertTrue(C.ATTACK_ANGLE_MIN <= r.angle <= C.ATTACK_ANGLE_MAX,
                                        f"level {lv + 1}: guard at {r.angle}")
                        if r.feint_angle is not None:
                            self.assertTrue(C.ATTACK_ANGLE_MIN <= r.feint_angle <= C.ATTACK_ANGLE_MAX)

    def test_sweep_stays_in_range(self):
        b = Battle(2, rng=random.Random(1))
        b.force_guard = True
        b._start_round()
        r = b.round
        self.assertEqual(r.motion, "sweep")
        seen = []
        for _ in range(600):                        # 10 s of motion, never resolve
            b._move_guard(r, PlayerInput(angle=90), 1 / 60, b.cfg)
            seen.append(r.angle)
        self.assertGreaterEqual(min(seen), C.ATTACK_ANGLE_MIN)
        self.assertLessEqual(max(seen), C.ATTACK_ANGLE_MAX)
        self.assertLess(min(seen), 45)              # really sweeps across the range
        self.assertGreater(max(seen), 135)

    def test_track_never_goes_horizontal(self):
        b = Battle(3, rng=random.Random(1))
        b.force_guard = True
        b._start_round()
        r = b.round
        self.assertEqual(r.motion, "track")
        for _ in range(300):                        # sword upright: perpendicular is horizontal
            b._move_guard(r, PlayerInput(angle=90), 1 / 60, b.cfg)
        self.assertIn(round(r.angle), (C.ATTACK_ANGLE_MIN, C.ATTACK_ANGLE_MAX))
        for _ in range(300):                        # sword at 40: guard goes to 130
            b._move_guard(r, PlayerInput(angle=40), 1 / 60, b.cfg)
        self.assertAlmostEqual(r.angle, 130, delta=1)

    def test_double_attack(self):
        b = Battle(1, rng=random.Random(4))
        b.base_cfg["double"] = 1.0
        b.base_cfg["guard_ratio"] = 0.0
        run_until(b, lambda: b.phase == "round")
        first = b.round.angle
        run_until(b, lambda: b.round.followup)
        self.assertEqual(b.phase, "round")
        self.assertGreaterEqual(line_diff(first, b.round.angle), C.DOUBLE_MIN_DIFF - 1e-9)
        self.assertEqual(b.player_hp, C.PLAYER_HP - b.cfg["damage"])   # first hit landed
        run_until(b, lambda: b.phase == "result")
        self.assertEqual(b.player_hp, C.PLAYER_HP - 2 * b.cfg["damage"])

    def test_stun_combo(self):
        b = Battle(1, rng=random.Random(2))
        b.next_stunned = b.force_guard = True
        b._start_round()
        g = b.round.angle
        for i, extra in enumerate((0, 5, 10)):     # "命中" (20) + combo bonus
            ev = b.update(1 / 60, PlayerInput(angle=g, swing_angle=(g + 20) % 180))
            self.assertEqual(ev[0][2].damage_to_slime, 20 + extra)
            b.update(1 / 60, PlayerInput(angle=g))
        self.assertEqual(b.phase, "result")         # 3 swings used up
        self.assertEqual(b.slime_hp, b.slime_max - 75)
        self.assertIn("3 連擊", b.outcome.title)

    def test_feint_leaves_time_to_react(self):
        b = Battle(4, rng=random.Random(6), profile=C.INPUT_PROFILES["debug"])
        b.base_cfg["feint"] = 1.0
        b.base_cfg["guard_ratio"] = 0.0
        run_until(b, lambda: b.phase == "round")
        events = run_until(b, lambda: b.round.feinted)
        self.assertIn(("feint",), events)
        r = b.round
        self.assertGreaterEqual(r.window - r.elapsed, C.FEINT_REACT_S - 1e-9)
        # react only after the switch: guard perpendicular to the NEW line -> blocked
        new = r.angle
        run_until(b, lambda: b.phase == "result",
                  inp=lambda: PlayerInput(angle=(new + 90) % 180, guarding=True, guard_held_s=1.0))
        self.assertEqual(b.outcome.damage_to_player, 0)

    def test_armored_and_heavy(self):
        self.assertEqual(resolve_player_attack(100, 120, armored=True).damage_to_slime, 3)
        self.assertEqual(resolve_player_attack(100, 105, armored=True).damage_to_slime, 30)
        heavy = resolve_slime_attack(45, True, 135, 1.0, 30, block_mult=0.3)
        self.assertEqual(heavy.damage_to_player, 9)
        self.assertEqual(resolve_slime_attack(45, True, 135, 0.1, 30, block_mult=0.3).damage_to_player, 0)

    def test_boss_phases(self):
        b = Battle(6, rng=random.Random(3))
        self.assertEqual(b.cfg["guard_motion"], "sweep")
        run_until(b, lambda: b.phase == "round")
        b.slime_hp = int(b.slime_max * 0.5)
        b._finish(b._combo_summary(b.round) if b.round.stunned
                  else resolve_player_attack(0, 90))
        events = run_until(b, lambda: b.phase != "result")
        self.assertEqual(b.phase, "roar")
        self.assertEqual(b.phase_index, 1)
        self.assertTrue(any(e[0] == "phase" for e in events))
        self.assertEqual(b.cfg["guard_motion"], "track")
        run_until(b, lambda: b.phase == "round")
        b.slime_hp = 1                              # skip straight past the last threshold
        b._finish(resolve_player_attack(0, 90))
        run_until(b, lambda: b.phase != "result")
        self.assertEqual(b.phase_index, 2)
        self.assertEqual(b.cfg["guard_motion"], "mixed")


class Profiles(unittest.TestCase):
    def _late_guard(self, profile_name):
        """Guard goes up 0.1 s AFTER the timer bar ends (input lag)."""
        b = Battle(0, rng=random.Random(5), profile=C.INPUT_PROFILES[profile_name])
        while not (b.phase == "round" and b.round.kind == "attack"):
            b.update(1 / 60, PlayerInput(angle=90))
        a = b.round.angle
        while b.phase == "round":
            late = b.round.elapsed >= b.round.window + 0.1
            b.update(1 / 60, PlayerInput(angle=(a + 90) % 180, guarding=late, guard_held_s=0.05))
        return b.outcome

    def test_old_firmware_tolerates_lag(self):
        self.assertEqual(self._late_guard("debug").damage_to_player, 0)
        self.assertGreater(self._late_guard("game").damage_to_player, 0)

    def test_old_firmware_gets_more_time(self):
        b = Battle(0, rng=random.Random(1), profile=C.INPUT_PROFILES["debug"])
        while b.phase != "round":
            b.update(1 / 60, PlayerInput(angle=90))
        self.assertAlmostEqual(b.round.window, C.LEVELS[0]["window"] + 0.3)

    def test_format_detection(self):
        from controller import ProcessSource
        src = ProcessSource(["unused"])
        src._feed_line("dX:-66 dY:23 dZ:64 | LR: RIGHT FB: -")
        self.assertEqual(src.fmt, "debug")
        src._feed_line("[BTN] short")
        self.assertEqual(src.fmt, "debug")      # button lines don't change the format
        src._feed_line("G,1,2,0")
        self.assertEqual(src.fmt, "game")
        samples, events = src.poll()
        self.assertEqual(len(samples), 2)
        self.assertEqual(events, ["short"])


class Parsing(unittest.TestCase):
    def test_game_line(self):
        self.assertEqual(parse_line("G,23,-41,0\r\n"), [("sample", 23, -41)])
        self.assertEqual(parse_line("G,1,2,2"), [("sample", 1, 2), ("button", "long")])
        self.assertEqual(parse_line("G,1,x,0"), [])

    def test_debug_lines(self):
        self.assertEqual(parse_line("dX:-66 dY:23 dZ:64 | LR: RIGHT FB: -"), [("sample", 23, 64)])
        self.assertEqual(parse_line("[BTN] short"), [("button", "short")])
        self.assertEqual(parse_line("GY-61 Tilt LED Test Started"), [("reset",)])
        self.assertEqual(parse_line("garbage"), [])


class Pose(unittest.TestCase):
    def test_calibration_angle(self):
        cal = Calibration(dy0=10, dz0=60, dz_left=0, dz_right=150, dy_front=-60, dy_back=80)
        self.assertEqual(cal.angle(60), 90)
        self.assertEqual(cal.angle(0), 0)
        self.assertEqual(cal.angle(150), 180)
        self.assertAlmostEqual(cal.angle(30), 45)
        self.assertEqual(cal.angle(-50), 0)   # clamped

    def test_swing_uses_angle_before_the_swing(self):
        p = PoseTracker(DEFAULT_CALIBRATION)   # dz = angle - 90, front = dy -90
        t = 0.0
        for _ in range(10):                    # hold 45 deg, neutral
            p.feed(t, 0, -45); t += 0.04
        p.feed(t, -30, -20); t += 0.04         # tilting forward drags dZ
        p.feed(t, -60, 10)                     # past ATTACK_ON -> swing
        swing = p.take_swing()
        self.assertIsNotNone(swing)
        self.assertAlmostEqual(swing, 45, delta=1)
        p.feed(t + 0.04, -80, 10)              # still forward: no second swing
        self.assertIsNone(p.take_swing())

    def test_guard_hysteresis(self):
        p = PoseTracker(DEFAULT_CALIBRATION)
        p.feed(0.0, 40, 0)
        self.assertTrue(p.guarding)
        p.feed(0.1, 30, 0)                     # 0.33: between OFF and ON, stays up
        self.assertTrue(p.guarding)
        p.feed(0.2, 20, 0)
        self.assertFalse(p.guarding)


if __name__ == "__main__":
    unittest.main()
