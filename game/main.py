"""史萊姆劍士 (working title) - hold the breadboard like a sword and fight slimes.

Run:
    python game/main.py                 # macOS: reads HC-06 through tools/hc06read
    python game/main.py --serial COM5   # Windows: HC-06 serial port
    python game/main.py --keyboard      # no hardware: ←/→ turn, ↑ swing, hold ↓ guard

Controls: Enter/Space = short press, C = long press, R = reconnect, F1 = debug, Esc = back / quit.
If the controller goes silent mid-fight the game pauses, reconnects, and resumes after a countdown.
All art is placeholder shapes.
"""
from __future__ import annotations

import argparse
import math
import os
import random
import sys
import time
from pathlib import Path

import pygame

import config as C
from combat import Battle, PlayerInput, line_diff
from controller import (DEFAULT_CALIBRATION, Calibration, KeyboardSource, PoseTracker,
                        ProcessSource, SerialSource)

ROOT = Path(__file__).resolve().parent
CAL_PATH = ROOT / "calibration.json"
HC06READ = ROOT.parent / "tools" / "hc06read" / "hc06read"

FONT_FILES = [
    "/System/Library/Fonts/STHeiti Medium.ttc",
    "/System/Library/Fonts/Hiragino Sans GB.ttc",
    "/System/Library/Fonts/PingFang.ttc",
    "C:/Windows/Fonts/msjh.ttc",
    "C:/Windows/Fonts/msjhbd.ttc",
    "C:/Windows/Fonts/mingliu.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc",
]

WHITE = (240, 240, 245)
GREY = (150, 150, 160)
DARK = (25, 22, 35)
GOOD = (110, 230, 130)
BAD = (255, 95, 90)
NEUTRAL = (240, 210, 110)
GUARD_BLUE = (90, 170, 255)
ATTACK_RED = (255, 70, 70)
GOLD = (255, 215, 90)
TONE = {"good": GOOD, "bad": BAD, "neutral": NEUTRAL}

SLIME_C = (640, 300)
PIVOT = (640, 700)
SWORD_LEN = 280
CAL_STEPS = [
    ("neutral", "保持直立不動", "像握劍一樣把麵包板立起來，拿穩"),
    ("left", "往左傾到底", "傾到你覺得舒服的最左邊，停住"),
    ("right", "往右傾到底", "傾到你覺得舒服的最右邊，停住"),
    ("front", "往前傾：揮劍姿勢", "做出揮劍到底的姿勢，停住"),
    ("back", "往後仰：舉盾姿勢", "做出舉盾的姿勢，停住"),
]


# ====================================================================== helpers
def load_font(size: int) -> pygame.font.Font:
    for path in FONT_FILES:
        if os.path.exists(path):
            try:
                return pygame.font.Font(path, size)
            except (OSError, RuntimeError):
                pass
    return pygame.font.SysFont("microsoftjhenghei,pingfangtc,heititc,notosanscjktc", size)


def line_vec(angle: float, length: float) -> tuple[float, float]:
    """Screen vector of a line at `angle` (0 = left, 90 = up, 180 = right)."""
    phi = math.radians(180.0 - angle)
    return math.cos(phi) * length, -math.sin(phi) * length


def thick_line(surf, color, p1, p2, width: int) -> None:
    pygame.draw.line(surf, color, p1, p2, width)
    r = max(1, width // 2)
    pygame.draw.circle(surf, color, (int(p1[0]), int(p1[1])), r)
    pygame.draw.circle(surf, color, (int(p2[0]), int(p2[1])), r)


def centered_line(surf, color, center, angle, length, width, alpha=255) -> None:
    vx, vy = line_vec(angle, length / 2)
    p1, p2 = (center[0] - vx, center[1] - vy), (center[0] + vx, center[1] + vy)
    if alpha >= 255:
        thick_line(surf, color, p1, p2, width)
    else:
        layer = pygame.Surface(surf.get_size(), pygame.SRCALPHA)
        thick_line(layer, (*color[:3], int(alpha)), p1, p2, width)
        surf.blit(layer, (0, 0))


def dashed_line(surf, color, center, angle, length, width, dash=18) -> None:
    vx, vy = line_vec(angle, 1.0)
    n = int(length // dash)
    for i in range(n):
        if i % 2:
            continue
        a = -length / 2 + i * dash
        b = a + dash
        pygame.draw.line(surf, color, (center[0] + vx * a, center[1] + vy * a),
                         (center[0] + vx * b, center[1] + vy * b), width)


def blit_text(surf, text, font, color, pos, anchor="center", shadow=True) -> pygame.Rect:
    img = font.render(text, True, color)
    rect = img.get_rect(**{anchor: pos})
    if shadow:
        surf.blit(font.render(text, True, (0, 0, 0)), rect.move(2, 2))
    surf.blit(img, rect)
    return rect


def bar(surf, rect, frac, color, bg=(60, 55, 75)) -> None:
    pygame.draw.rect(surf, bg, rect, border_radius=6)
    inner = pygame.Rect(rect)
    inner.width = int(rect[2] * max(0.0, min(1.0, frac)))
    if inner.width:
        pygame.draw.rect(surf, color, inner, border_radius=6)
    pygame.draw.rect(surf, (0, 0, 0), rect, 2, border_radius=6)


def lighten(c, k=0.35):
    return tuple(int(v + (255 - v) * k) for v in c[:3])


# ====================================================================== game
class Game:
    def __init__(self, source, start_level: int = 0):
        pygame.init()
        pygame.display.set_caption("史萊姆劍士（原型）")
        self.screen = pygame.display.set_mode((C.WIDTH, C.HEIGHT))
        self.world = pygame.Surface((C.WIDTH, C.HEIGHT))
        self.clock = pygame.time.Clock()
        self.f_huge, self.f_big, self.f_mid = load_font(72), load_font(44), load_font(30)
        self.f_small, self.f_tiny = load_font(22), load_font(17)
        self.bg = self._make_background()

        self.source = source
        self.keyboard = isinstance(source, KeyboardSource)
        self.cal = DEFAULT_CALIBRATION if self.keyboard else Calibration.load(CAL_PATH)
        self.profile = C.INPUT_PROFILES[source.fmt]
        self.pose = PoseTracker(self.cal or DEFAULT_CALIBRATION, self.profile)
        self.last_raw: tuple[int, int] | None = None

        self.t = 0.0
        self.scene = "title"
        self.level = start_level
        self.battle: Battle | None = None
        self.paused = False
        self.link = "ok"           # "ok" / "lost" (auto-paused) / "resume" (countdown)
        self.resume_timer = 0.0
        self.debug = False
        self.effects: list[dict] = []
        self.shake = 0.0
        self.cal_state: dict | None = None
        self.after_cal = "title"

    # ------------------------------------------------------------------ loop
    def run(self, quit_after: float | None = None) -> None:
        self.source.start()
        running = True
        while running:
            dt = min(self.clock.tick(C.FPS) / 1000.0, 0.05)
            self.t += dt
            buttons: list[str] = []
            for ev in pygame.event.get():
                if ev.type == pygame.QUIT:
                    running = False
                elif ev.type == pygame.KEYDOWN:
                    if ev.key == pygame.K_ESCAPE:
                        if self.scene == "title":
                            running = False
                        else:
                            self.scene, self.paused, self.cal_state = "title", False, None
                    elif ev.key in (pygame.K_RETURN, pygame.K_SPACE):
                        buttons.append("short")
                    elif ev.key == pygame.K_c:
                        buttons.append("long")
                    elif ev.key == pygame.K_F1:
                        self.debug = not self.debug
                    elif ev.key == pygame.K_r and not self.keyboard:
                        self.source.restart()

            if self.keyboard:
                k = pygame.key.get_pressed()
                self.source.update_keys(dt, k[pygame.K_LEFT] or k[pygame.K_a],
                                        k[pygame.K_RIGHT] or k[pygame.K_d],
                                        k[pygame.K_UP] or k[pygame.K_w],
                                        k[pygame.K_DOWN] or k[pygame.K_s])
            samples, events = self.source.poll()
            if C.INPUT_PROFILES[self.source.fmt] is not self.profile:  # firmware format changed
                self.profile = C.INPUT_PROFILES[self.source.fmt]
                self.pose.profile = self.profile
                if self.battle:
                    self.battle.profile = self.profile
            for t, dy, dz in samples:
                self.last_raw = (dy, dz)
                if self.cal_state is not None:
                    self.cal_state["samples"].append((t, dy, dz))
                self.pose.feed(t, dy, dz)
            buttons += [e for e in events if e in ("short", "long")]

            getattr(self, f"update_{self.scene}")(dt, buttons)
            self.draw()
            pygame.display.flip()
            if quit_after is not None and self.t >= quit_after:
                running = False
        self.source.stop()
        pygame.quit()

    @property
    def data_fresh(self) -> bool:
        return time.monotonic() - self.source.last_sample_t < C.NO_DATA_WARN_S

    # ------------------------------------------------------------------ scenes
    def start_calibration(self, after: str) -> None:
        self.after_cal = after
        self.cal_state = {"step": 0, "timer": C.CAL_STEP_S, "samples": [], "values": {}, "msg": ""}
        self.scene = "calibrate"

    def start_level(self, index: int, player_hp: int = C.PLAYER_HP) -> None:
        self.level = index
        self.battle = Battle(index, player_hp=player_hp, profile=self.profile)
        self.effects.clear()
        self.paused = False
        self.link = "ok"
        self.pose.swings.clear()
        self.scene = "battle"

    def update_title(self, dt, buttons):
        if "long" in buttons and not self.keyboard:
            self.start_calibration("title")
        elif "short" in buttons:
            if self.cal is None:
                self.start_calibration("battle_new")
            else:
                self.start_level(self.level)

    def update_calibrate(self, dt, buttons):
        st = self.cal_state
        st["timer"] -= dt
        if st["timer"] > 0:
            return
        key = CAL_STEPS[st["step"]][0]
        now = time.monotonic()
        recent = [(dy, dz) for t, dy, dz in st["samples"] if now - t <= C.CAL_SAMPLE_S]
        st["samples"].clear()
        st["timer"] = C.CAL_STEP_S
        if not recent:
            st["msg"] = "沒有收到控制器資料，請確認 HC-06 已連線"
            return
        dy = sorted(r[0] for r in recent)[len(recent) // 2]
        dz = sorted(r[1] for r in recent)[len(recent) // 2]
        v = st["values"]
        bad = None
        if key == "neutral":
            v["dy0"], v["dz0"] = dy, dz
        elif key == "left":
            v["dz_left"] = dz
            if abs(dz - v["dz0"]) < C.CAL_MIN_RANGE:
                bad = "往左的幅度太小"
        elif key == "right":
            v["dz_right"] = dz
            if abs(dz - v["dz0"]) < C.CAL_MIN_RANGE:
                bad = "往右的幅度太小"
            elif (dz - v["dz0"]) * (v["dz_left"] - v["dz0"]) >= 0:
                bad = "左右讀到同一邊，請確認方向"
        elif key == "front":
            v["dy_front"] = dy
            if abs(dy - v["dy0"]) < C.CAL_MIN_RANGE:
                bad = "往前的幅度太小"
        elif key == "back":
            v["dy_back"] = dy
            if abs(dy - v["dy0"]) < C.CAL_MIN_RANGE:
                bad = "往後的幅度太小"
            elif (dy - v["dy0"]) * (v["dy_front"] - v["dy0"]) >= 0:
                bad = "前後讀到同一邊，請確認方向"
        if bad:
            st["msg"] = bad + "，再做一次"
            return
        st["msg"] = ""
        st["step"] += 1
        if st["step"] < len(CAL_STEPS):
            return
        self.cal = Calibration(**v)
        self.cal.save(CAL_PATH)
        self.pose = PoseTracker(self.cal, self.profile)
        self.cal_state = None
        if self.after_cal == "battle_new":
            self.start_level(self.level)
        elif self.after_cal == "battle" and self.battle:
            self.scene, self.paused = "battle", True
        else:
            self.scene = "title"

    def _update_link(self, dt) -> bool:
        """Auto-pause when the controller goes silent. Returns True while the battle may run."""
        if self.keyboard:
            return True
        silent = time.monotonic() - self.source.last_sample_t
        if self.link == "ok" and silent > C.DISCONNECT_PAUSE_S:
            self.link = "lost"
        elif self.link == "lost" and silent < 0.5:
            self.link, self.resume_timer = "resume", C.RESUME_COUNTDOWN_S
        elif self.link == "resume":
            if silent > C.DISCONNECT_PAUSE_S:
                self.link = "lost"
            else:
                self.resume_timer -= dt
                if self.resume_timer <= 0:
                    self.link = "ok"
                    self.pose.swings.clear()
        return self.link == "ok"

    def update_battle(self, dt, buttons):
        b = self.battle
        if not self._update_link(dt):
            self.pose.take_swing()  # ignore input while reconnecting / counting down
            self.shake = max(0.0, self.shake - dt)
            return
        if "long" in buttons and not self.keyboard:
            self.start_calibration("battle")
            return
        if "short" in buttons:
            self.paused = not self.paused
        swing = self.pose.take_swing()
        self.shake = max(0.0, self.shake - dt)
        self.effects = [e for e in self.effects if self.t - e["t0"] < e["dur"]]
        if self.paused:
            return
        inp = PlayerInput(
            angle=self.pose.angle if self.data_fresh else None,
            guarding=self.pose.guarding and self.data_fresh,
            guard_held_s=self.pose.guard_held_s(time.monotonic()),
            swing_angle=swing,
        )
        events = b.update(dt, inp)
        used_swing = False
        for ev in events:
            if ev[0] == "slash":
                used_swing = True
                out = ev[2]
                col = GOLD if out.perfect else (WHITE if out.damage_to_slime else GREY)
                self._fx("slash", 0.35, angle=ev[1], color=col)
                if out.damage_to_slime:
                    self._fx("number", 0.9, text=f"-{out.damage_to_slime}", color=col,
                             pos=(SLIME_C[0] + random.randint(-40, 40), SLIME_C[1] - 60))
                else:
                    self._fx("spark", 0.3, pos=SLIME_C, color=GUARD_BLUE)
            elif ev[0] == "phase":
                self.shake = 0.6
                self._fx("flash", 0.6, color=(200, 60, 200))
            elif ev[0] == "impact":
                out = ev[1]
                if out.damage_to_player:
                    self.shake = 0.35
                    self._fx("flash", 0.35, color=(255, 40, 40))
                    self._fx("number", 0.9, text=f"-{out.damage_to_player}", color=BAD,
                             pos=(PIVOT[0], PIVOT[1] - 200))
                else:
                    self._fx("spark", 0.35, pos=self._sword_mid(), color=GOLD if out.perfect else WHITE)
                    if out.perfect:
                        self._fx("flash", 0.3, color=GOLD)
        if swing is not None and not used_swing:
            self._fx("slash", 0.2, angle=swing, color=GREY)  # whiff: nothing to hit
        if b.phase == "won":
            self.scene = "victory" if b.level_index == len(C.LEVELS) - 1 else "clear"
        elif b.phase == "lost":
            self.scene = "gameover"

    def update_clear(self, dt, buttons):
        self.pose.take_swing()
        if "short" in buttons:  # HP carries over, plus a little healing
            hp = min(C.PLAYER_HP, self.battle.player_hp + C.HP_REGEN_BETWEEN_LEVELS)
            self.start_level(self.level + 1, hp)

    def update_gameover(self, dt, buttons):
        self.pose.take_swing()
        if "short" in buttons:
            self.start_level(self.level)

    def update_victory(self, dt, buttons):
        self.pose.take_swing()
        if "short" in buttons:
            self.level = 0
            self.scene = "title"

    # ------------------------------------------------------------------ drawing
    def _fx(self, kind, dur, **kw):
        self.effects.append(dict(kind=kind, dur=dur, t0=self.t, **kw))

    def _sword_mid(self):
        a = self.pose.angle if self.pose.angle is not None else 90.0
        vx, vy = line_vec(a, SWORD_LEN * 0.6)
        return (PIVOT[0] + vx, PIVOT[1] + vy)

    def _make_background(self) -> pygame.Surface:
        bg = pygame.Surface((C.WIDTH, C.HEIGHT))
        for y in range(C.HEIGHT):
            k = y / C.HEIGHT
            bg.fill((int(30 + 25 * k), int(28 + 30 * k), int(55 + 15 * k)), (0, y, C.WIDTH, 1))
        pygame.draw.ellipse(bg, (45, 70, 60), (240, 360, 800, 120))
        pygame.draw.ellipse(bg, (55, 85, 70), (300, 375, 680, 85))
        return bg

    def draw(self):
        getattr(self, f"draw_{self.scene}")()
        if self.debug:
            self._draw_debug()

    def _draw_status(self, surf):
        fresh = self.data_fresh
        color = GOOD if fresh else BAD
        label = f"{self.source.name}  {self.source.rate_hz:4.1f} Hz"
        blit_text(surf, label, self.f_tiny, color, (C.WIDTH - 16, 10), "topright")
        blit_text(surf, self.source.status[:48], self.f_tiny, GREY, (C.WIDTH - 16, 32), "topright")
        if not fresh and not self.keyboard:
            blit_text(surf, "沒有收到控制器資料", self.f_small, BAD, (C.WIDTH - 16, 56), "topright")
        elif not self.keyboard:
            blit_text(surf, self.profile["label"], self.f_tiny,
                      NEUTRAL if self.source.fmt == "debug" else GREY, (C.WIDTH - 16, 56), "topright")

    def draw_title(self):
        s = self.screen
        s.blit(self.bg, (0, 0))
        self._draw_slime(s, C.LEVELS[0]["color"], 1.0, 1.0, None)
        blit_text(s, "史萊姆劍士", self.f_huge, WHITE, (640, 90))
        blit_text(s, "（原型．素材為暫代）", self.f_small, GREY, (640, 145))
        lines = [
            "把麵包板當成劍：左右傾斜為劍的角度，前傾揮劍，後仰格擋",
            "史萊姆架盾（藍線）→ 揮劍，讓劍和藍線「平行」才砍得進去",
            "史萊姆攻擊（紅線）→ 舉盾，讓盾和紅線「垂直」才擋得住",
        ]
        for i, line in enumerate(lines):
            blit_text(s, line, self.f_small, WHITE, (640, 470 + i * 34))
        if self.keyboard:
            hint = "鍵盤模式：←/→ 轉劍、↑ 揮劍、按住 ↓ 防禦｜Enter 開始"
        elif self.cal is None:
            hint = "短按按鈕（或 Enter）開始：會先進行角度校正"
        else:
            hint = "短按（Enter）開始｜長按重新校正｜R 重新連線"
        blit_text(s, hint, self.f_mid, NEUTRAL, (640, 610))
        blit_text(s, f"從第 {self.level + 1} 關開始｜Esc 離開｜F1 除錯資訊", self.f_tiny, GREY, (640, 660))
        self._draw_status(s)

    def draw_calibrate(self):
        s = self.screen
        s.blit(self.bg, (0, 0))
        st = self.cal_state
        key, title, sub = CAL_STEPS[st["step"]]
        blit_text(s, f"角度校正 {st['step'] + 1} / {len(CAL_STEPS)}", self.f_mid, GREY, (640, 70))
        blit_text(s, title, self.f_huge, WHITE, (640, 170))
        blit_text(s, sub, self.f_small, GREY, (640, 235))
        frac = 1 - st["timer"] / C.CAL_STEP_S
        pygame.draw.circle(s, (60, 55, 75), (640, 400), 90)
        pygame.draw.arc(s, GOLD, (550, 310, 180, 180), math.pi / 2,
                        math.pi / 2 + 2 * math.pi * frac, 12)
        blit_text(s, f"{st['timer']:.1f}", self.f_big, WHITE, (640, 400))
        if st["timer"] <= C.CAL_SAMPLE_S:
            blit_text(s, "記錄中，請保持不動", self.f_small, GOLD, (640, 525))
        if st["msg"]:
            blit_text(s, st["msg"], self.f_mid, BAD, (640, 580))
        if self.last_raw:
            blit_text(s, f"dY {self.last_raw[0]:4d}   dZ {self.last_raw[1]:4d}", self.f_small,
                      GREY, (640, 650))
        self._draw_status(s)

    def draw_battle(self):
        b, w = self.battle, self.world
        w.blit(self.bg, (0, 0))
        r = b.round
        cfg = b.cfg

        # --- slime body
        sx = sy = 1.0
        bob = math.sin(self.t * 3.0) * 0.04
        sx, sy = 1 - bob, 1 + bob
        if b.phase == "round" and r.kind == "attack":
            p = r.progress
            sx, sy = 1 + 0.25 * p, 1 - 0.2 * p
        if b.phase == "won" or b.slime_hp <= 0:
            sx, sy = 1.5, 0.3
        stunned = (b.phase == "round" and r.stunned)
        color = cfg["color"]
        if b.phase_index > 0 or b.phase == "roar":  # angrier boss phases pulse
            color = lighten(color, 0.15 + 0.15 * math.sin(self.t * (14 if b.phase == "roar" else 8)))
        self._draw_slime(w, color, sx, sy, self.pose.angle, stunned=stunned)

        # --- slime line (guard = blue, attack = red)
        if b.phase == "round":
            if r.kind == "guard":
                gcol = GOLD if r.feinted and int(self.t * 20) % 2 else GUARD_BLUE
                centered_line(w, gcol, SLIME_C, r.angle, 380, 34, alpha=70)
                centered_line(w, gcol, SLIME_C, r.angle, 360, 14)
                label = f"盾 {r.angle:.0f}°"
            else:
                p = r.progress
                width = int(6 + 18 * p)
                col = GOLD if r.feinted and int(self.t * 20) % 2 else ATTACK_RED
                centered_line(w, col, SLIME_C, r.angle, 400, width + 22, alpha=50 + 120 * p)
                centered_line(w, col, SLIME_C, r.angle, 380, width)
                label = f"攻擊 {r.angle:.0f}°"
            vx, vy = line_vec(r.angle, 200)
            blit_text(w, label, self.f_tiny, WHITE, (SLIME_C[0] + vx + 10, SLIME_C[1] + vy - 14))
            # tutorial ghost on level 1: the line your sword should match
            if b.level_index == 0:
                target = r.angle if r.kind == "guard" else (r.angle + 90) % 180
                vx, vy = line_vec(target, SWORD_LEN / 2)
                dashed_line(w, (200, 200, 120), (PIVOT[0] + vx, PIVOT[1] + vy), target, SWORD_LEN, 3)

        # --- effects in world space
        for e in self.effects:
            k = (self.t - e["t0"]) / e["dur"]
            if e["kind"] == "slash":
                centered_line(w, e["color"], SLIME_C, e["angle"], 460, max(2, int(18 * (1 - k))),
                              alpha=255 * (1 - k))
            elif e["kind"] == "spark":
                for i in range(10):
                    a = i / 10 * math.tau
                    r0, r1 = 20 + 50 * k, 40 + 70 * k
                    pygame.draw.line(w, e["color"],
                                     (e["pos"][0] + math.cos(a) * r0, e["pos"][1] + math.sin(a) * r0),
                                     (e["pos"][0] + math.cos(a) * r1, e["pos"][1] + math.sin(a) * r1), 3)

        # --- player sword
        self._draw_sword(w)

        # --- shake + blit world
        ox = oy = 0
        if self.shake > 0:
            m = 14 * self.shake / 0.35
            ox, oy = random.uniform(-m, m), random.uniform(-m, m)
        s = self.screen
        s.fill(DARK)
        s.blit(w, (ox, oy))

        # --- HUD
        blit_text(s, "玩家", self.f_small, WHITE, (20, 14), "topleft")
        bar(s, (80, 18, 260, 22), b.player_hp / C.PLAYER_HP, GOOD)
        blit_text(s, f"{b.player_hp}", self.f_small, WHITE, (350, 14), "topleft")
        stage = f"（第 {b.phase_index + 1}/{b.phase_count} 階段）" if b.phase_count > 1 else ""
        blit_text(s, f"第 {b.level_index + 1}/{len(C.LEVELS)} 關  {cfg['name']}{stage}",
                  self.f_small, WHITE, (640, 8), "midtop")
        bar(s, (490, 40, 300, 18), b.slime_hp / b.slime_max, cfg["color"])
        self._draw_status(s)

        if b.phase == "intro":
            blit_text(s, f"{cfg['name']} 出現了！", self.f_big, WHITE, (640, 110))
            blit_text(s, cfg["intro"], self.f_small, NEUTRAL, (640, 160))
        elif b.phase == "roar":
            blit_text(s, b.phase_text, self.f_big, (255, 130, 220), (640, 120))
        elif b.phase == "round":
            if r.stunned:
                prompt, col = f"暈眩連斬！還能揮 {r.swings_left} 劍（和藍線平行）", GOLD
            elif r.kind == "guard":
                prompt = {"sweep": "擺動盾：抓準時機揮劍",
                          "track": "追蹤盾：先引誘再轉變攻勢"}.get(r.motion, "揮劍！讓劍和藍線平行")
                if cfg["armored"]:
                    prompt = "硬殼：完美斬擊才能擊破"
                col = GUARD_BLUE
            elif r.followup:
                prompt, col = "連擊！盾別放下，轉到和新紅線垂直", ATTACK_RED
            else:
                prompt, col = "防禦！往後仰，讓盾和紅線垂直", ATTACK_RED
            blit_text(s, prompt, self.f_mid, col, (640, 110))
            if r.followup and b.outcome:
                blit_text(s, f"第一擊：{b.outcome.title}", self.f_small, TONE[b.outcome.tone], (640, 155))
            bar(s, (440, 440, 400, 12), 1 - r.progress, NEUTRAL if r.progress < 0.7 else BAD)
            if self.pose.angle is not None:
                target = r.angle if r.kind == "guard" else (r.angle + 90) % 180
                d = line_diff(self.pose.angle, r.angle)
                blit_text(s, f"你的劍 {self.pose.angle:5.1f}°   史萊姆 {r.angle:5.1f}°   夾角 {d:4.1f}°"
                          f"   （目標 {target:.0f}°）", self.f_tiny, GREY, (640, 470))
        elif b.phase == "result" and b.outcome:
            blit_text(s, b.outcome.title, self.f_big, TONE[b.outcome.tone], (640, 110))
            blit_text(s, b.outcome.detail, self.f_small, WHITE, (640, 160))

        self._draw_meters(s)
        for e in self.effects:
            k = (self.t - e["t0"]) / e["dur"]
            if e["kind"] == "number":
                blit_text(s, e["text"], self.f_big, e["color"], (e["pos"][0], e["pos"][1] - 60 * k))
            elif e["kind"] == "flash":
                layer = pygame.Surface((C.WIDTH, C.HEIGHT), pygame.SRCALPHA)
                layer.fill((*e["color"], int(110 * (1 - k))))
                s.blit(layer, (0, 0))
        if self.link == "lost":
            self._overlay("控制器斷線", "重新連線中…　R 立即重連｜Esc 回標題", self.source.status)
        elif self.link == "resume":
            self._overlay("已重新連線", f"{math.ceil(self.resume_timer)} 秒後繼續，請擺好姿勢")
        elif self.paused:
            self._overlay("暫停", "短按繼續｜長按重新校正｜Esc 回標題")

    def draw_clear(self):
        self.draw_battle()
        self._overlay(f"擊敗{self.battle.cfg['name']}！",
                      f"短按進入第 {self.level + 2} 關（生命 +{C.HP_REGEN_BETWEEN_LEVELS}）")

    def draw_gameover(self):
        self.draw_battle()
        self._overlay("你倒下了…", "短按重新挑戰本關｜Esc 回標題")

    def draw_victory(self):
        self.draw_battle()
        self._overlay("全部通關！", "短按回到標題")

    def _overlay(self, title, sub, extra=None):
        layer = pygame.Surface((C.WIDTH, C.HEIGHT), pygame.SRCALPHA)
        layer.fill((0, 0, 0, 150))
        self.screen.blit(layer, (0, 0))
        blit_text(self.screen, title, self.f_huge, WHITE, (640, 320))
        blit_text(self.screen, sub, self.f_mid, NEUTRAL, (640, 400))
        if extra:
            blit_text(self.screen, extra, self.f_small, GREY, (640, 255))

    def _draw_slime(self, surf, color, sx, sy, look_angle, stunned=False):
        cx, cy = SLIME_C
        wob = math.sin(self.t * 12) * 0.06 if stunned else 0.0
        w, h = 240 * (sx + wob), 190 * (sy - wob)
        body = pygame.Rect(0, 0, w, h)
        body.midbottom = (cx, cy + 95)
        pygame.draw.ellipse(surf, (0, 0, 0), body.move(0, 6))
        pygame.draw.ellipse(surf, color, body)
        hl = pygame.Rect(0, 0, w * 0.35, h * 0.22)
        hl.center = (body.centerx - w * 0.2, body.top + h * 0.25)
        pygame.draw.ellipse(surf, lighten(color, 0.5), hl)
        ey = body.top + h * 0.45
        for ex in (cx - 45 * sx, cx + 45 * sx):
            if stunned:
                for d in (-1, 1):
                    pygame.draw.line(surf, DARK, (ex - 12, ey - 12 * d), (ex + 12, ey + 12 * d), 5)
                continue
            pygame.draw.circle(surf, WHITE, (int(ex), int(ey)), 20)
            px, py = (0.0, 6.0) if look_angle is None else line_vec(look_angle, 8)
            pygame.draw.circle(surf, DARK, (int(ex + px), int(ey + py)), 9)
        if stunned:
            for i in range(3):
                a = self.t * 4 + i * math.tau / 3
                blit_text(surf, "★", self.f_small, GOLD,
                          (cx + math.cos(a) * 90, body.top - 20 + math.sin(a) * 18))

    def _draw_sword(self, surf):
        a = self.pose.angle
        if a is None:
            blit_text(surf, "（沒有劍的資料）", self.f_small, GREY, (PIVOT[0], PIVOT[1] - 60))
            return
        vx, vy = line_vec(a, SWORD_LEN)
        tip = (PIVOT[0] + vx, PIVOT[1] + vy)
        if self.pose.guarding:
            thick_line(surf, (40, 70, 120), PIVOT, tip, 34)
            thick_line(surf, GUARD_BLUE, PIVOT, tip, 24)
            blit_text(surf, "防禦中", self.f_small, GUARD_BLUE, (tip[0], tip[1] - 26))
        else:
            ready = self.pose.armed
            thick_line(surf, (60, 60, 70), PIVOT, tip, 16)
            thick_line(surf, WHITE if ready else GREY, PIVOT, tip, 10)
        gx, gy = line_vec((a + 90) % 180, 40)  # cross guard
        hilt = (PIVOT[0] + vx * 0.12, PIVOT[1] + vy * 0.12)
        thick_line(surf, (170, 130, 60), (hilt[0] - gx, hilt[1] - gy), (hilt[0] + gx, hilt[1] + gy), 10)

    def _draw_meters(self, s):
        x0, y0, hgt = 24, 520, 160
        for i, (label, val, th, col) in enumerate((
                ("揮", self.pose.fwd, C.ATTACK_ON, WHITE),
                ("盾", self.pose.bwd, C.GUARD_ON, GUARD_BLUE))):
            x = x0 + i * 46
            pygame.draw.rect(s, (60, 55, 75), (x, y0, 26, hgt), border_radius=5)
            f = max(0.0, min(1.0, val))
            pygame.draw.rect(s, col, (x, y0 + hgt * (1 - f), 26, hgt * f), border_radius=5)
            ty = y0 + hgt * (1 - th)
            pygame.draw.line(s, GOLD, (x - 4, ty), (x + 30, ty), 2)
            blit_text(s, label, self.f_small, WHITE, (x + 13, y0 + hgt + 18))

    def _draw_debug(self):
        p = self.pose
        lines = [
            f"raw dY,dZ: {self.last_raw}",
            f"angle {p.angle if p.angle is None else round(p.angle, 1)}  raw {p.raw_angle and round(p.raw_angle, 1)}",
            f"fwd {p.fwd:.2f}  bwd {p.bwd:.2f}  armed {p.armed}  guard {p.guarding}",
            f"cal {self.cal}",
        ]
        for i, line in enumerate(lines):
            blit_text(self.screen, line, self.f_tiny, (180, 255, 180), (10, 80 + i * 20), "topleft")


# ====================================================================== entry
def make_source(args):
    if args.keyboard:
        return KeyboardSource()
    if args.serial:
        return SerialSource(args.serial)
    if sys.platform == "darwin":
        exe = Path(args.hc06read) if args.hc06read else HC06READ
        if exe.exists():
            return ProcessSource([str(exe)] + ([args.address] if args.address else []))
        print(f"找不到 {exe}，請先執行 tools/hc06read/build.sh。改用鍵盤模式。")
    else:
        print("請用 --serial COM5 指定 HC-06 的序列埠。改用鍵盤模式。")
    return KeyboardSource()


def main():
    ap = argparse.ArgumentParser(description="史萊姆劍士（原型）")
    ap.add_argument("--keyboard", action="store_true", help="用鍵盤代替控制器")
    ap.add_argument("--serial", metavar="PORT", help="HC-06 序列埠，例如 COM5（Windows）")
    ap.add_argument("--hc06read", metavar="PATH", help="hc06read 的路徑（macOS）")
    ap.add_argument("--address", help="HC-06 藍牙位址，例如 98-DA-60-0F-F1-13")
    ap.add_argument("--level", type=int, default=1, choices=range(1, len(C.LEVELS) + 1),
                    help="從第幾關開始")
    ap.add_argument("--quit-after", type=float, help=argparse.SUPPRESS)
    args = ap.parse_args()
    Game(make_source(args), start_level=args.level - 1).run(quit_after=args.quit_after)


if __name__ == "__main__":
    main()
