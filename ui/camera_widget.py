# ui/camera_widget.py
# Camera Widget - handles OpenCV camera capture, runs hand tracking, routes gestures to instruments, and draws overlays

import cv2
import numpy as np
import time
import math
import threading
from tkinter import Canvas
from PIL import Image, ImageTk
from models.config import (
    CAMERA_INDEX, FRAME_WIDTH, FRAME_HEIGHT, FPS_TARGET,
    COLOR_ACTIVE, COLOR_INACTIVE, COLOR_PINCH, COLOR_HOVER, COLOR_TEXT, COLOR_DIM_TEXT, COLOR_BG_BAR, COLOR_GLOW,
    COLOR_ACCENT, COLOR_TRAIL, PAD_COLORS, C_WHITE_KEY, C_WHITE_PRESSED, C_WHITE_HOVER,
    C_BLACK_KEY, C_BLACK_PRESSED, C_BLACK_HOVER, C_LABEL_WHITE, C_LABEL_BLACK,
    LEFT_WHEEL_CENTER, RIGHT_WHEEL_CENTER, WHEEL_RADIUS_RATIO,
    PINCH_THRESHOLD_REL, KEYBOARD_Y, PAD_W, PAD_H, WHITE_KEY_H
)
from gesture.hand_tracker import HandTracker
from gesture.chord_module import ROOT_NOTES, CHORD_QUALITIES
from audio.audio_engine import KEYBOARD_INSTRUMENTS

# Layout helpers for drawing rounded rects
def draw_rounded_rect(img, pt1, pt2, color, thickness, radius=10):
    x1, y1 = pt1
    x2, y2 = pt2
    w = x2 - x1
    h = y2 - y1
    r = min(radius, w // 2, h // 2)
    if thickness < 0:
        cv2.rectangle(img, (x1 + r, y1), (x2 - r, y2), color, -1)
        cv2.rectangle(img, (x1, y1 + r), (x2, y2 - r), color, -1)
        cv2.circle(img, (x1 + r, y1 + r), r, color, -1)
        cv2.circle(img, (x2 - r, y1 + r), r, color, -1)
        cv2.circle(img, (x1 + r, y2 - r), r, color, -1)
        cv2.circle(img, (x2 - r, y2 - r), r, color, -1)
    else:
        cv2.line(img, (x1 + r, y1), (x2 - r, y1), color, thickness, cv2.LINE_AA)
        cv2.line(img, (x1 + r, y2), (x2 - r, y2), color, thickness, cv2.LINE_AA)
        cv2.line(img, (x1, y1 + r), (x1, y2 - r), color, thickness, cv2.LINE_AA)
        cv2.line(img, (x2, y1 + r), (x2, y2 - r), color, thickness, cv2.LINE_AA)
        cv2.ellipse(img, (x1 + r, y1 + r), (r, r), 180, 0, 90, color, thickness, cv2.LINE_AA)
        cv2.ellipse(img, (x2 - r, y1 + r), (r, r), 270, 0, 90, color, thickness, cv2.LINE_AA)
        cv2.ellipse(img, (x1 + r, y2 - r), (r, r), 90, 0, 90, color, thickness, cv2.LINE_AA)
        cv2.ellipse(img, (x2 - r, y2 - r), (r, r), 0, 0, 90, color, thickness, cv2.LINE_AA)

class CameraThread(threading.Thread):
    def __init__(self, app_state, callback):
        super().__init__(daemon=True)
        self.app_state = app_state # dict containing active_mode, engines, etc.
        self.callback = callback
        self.running = False
        
        # Initialize resources in thread
        self.tracker = None
        self.cap = None
        self.fps_buffer = []
        self.target_w = 640
        self.target_h = 360

    def run(self):
        self.running = True
        self.cap = cv2.VideoCapture(CAMERA_INDEX)
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, FRAME_WIDTH)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, FRAME_HEIGHT)
        self.cap.set(cv2.CAP_PROP_FPS, FPS_TARGET)
        self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

        self.tracker = HandTracker()
        print("[CAMERA] Thread started, capture opened.")

        last_time = time.perf_counter()

        while self.running:
            t0 = time.perf_counter()
            ret, frame = self.cap.read()
            if not ret:
                time.sleep(0.01)
                continue

            frame = cv2.flip(frame, 1)
            h, w = frame.shape[:2]

            # ── Process Hand Tracking ─────────────────────────────────────────
            hands = self.tracker.process(frame)
            
            # Run Macro Gesture Control on first hand if enabled
            if len(hands) > 0 and self.app_state["gesture_control"].enabled:
                self.app_state["gesture_control"].process_hand_landmarks(hands[0].landmarks)

            # ── Route events to active instrument ─────────────────────────────
            mode = self.app_state["mode"] # "CHORDS", "KEYBOARD", "DRUMS"
            render_data = {}

            if mode == "CHORDS":
                render_data = self.app_state["chord_module"].update(hands, w, h)
                self._draw_chord_overlay(frame, render_data, w, h)
            elif mode == "KEYBOARD":
                render_data = self.app_state["keyboard_module"].update(hands, w, h)
                self._draw_keyboard_overlay(frame, render_data, w, h)
            elif mode == "DRUMS":
                render_data = self.app_state["drum_module"].update(hands, w, h)
                self._draw_drum_overlay(frame, render_data, w, h)

            # ── Draw Cursor Trails and Glows for Hands ────────────────────────
            self._draw_hand_cursors(frame, hands, w, h)

            # ── Calculate FPS & HUD Info ──────────────────────────────────────
            t1 = time.perf_counter()
            self.fps_buffer.append(1.0 / max(t1 - t0, 1e-6))
            if len(self.fps_buffer) > 30:
                self.fps_buffer.pop(0)
            avg_fps = sum(self.fps_buffer) / len(self.fps_buffer)

            # Draw Metronome indicator bar on top of camera feed
            self._draw_global_metronome_hud(frame, avg_fps, w, h)

            # ── Convert and Resize frame to Tkinter-compatible Image ──────────
            if self.target_w > 10 and self.target_h > 10:
                frame_resized = cv2.resize(frame, (self.target_w, self.target_h), interpolation=cv2.INTER_LINEAR)
            else:
                frame_resized = frame

            rgb = cv2.cvtColor(frame_resized, cv2.COLOR_BGR2RGB)
            pil_img = Image.fromarray(rgb)
            
            # Send back to GUI
            self.callback(pil_img, avg_fps)

            # Keep target frame rate
            elapsed = time.perf_counter() - t0
            sleep_time = max(0.001, (1.0 / FPS_TARGET) - elapsed)
            time.sleep(sleep_time)

        # Cleanup
        self.tracker.close()
        self.cap.release()
        print("[CAMERA] Thread stopped.")

    def stop(self):
        self.running = False

    # ── OpenCV Drawing Overlay Functions ──────────────────────────────────────

    def _draw_hand_cursors(self, frame, hands, w, h):
        mode = self.app_state["mode"]
        for hand in hands:
            tip = hand.tips["index"]
            trail = tip.trail
            
            # In keyboard mode, we use whether the note is locked to determine active cursor visual
            if mode == "KEYBOARD":
                hs = self.app_state["keyboard_module"].hand_state[hand.id]
                pinching = (hs["locked_midi"] is not None)
                p_dist = 0.0 if pinching else 0.60
            else:
                pinching = tip.pinching
                p_dist = tip.pinch_dist

            # Draw Trail
            if len(trail) >= 2:
                pts = [((int(x * w)), (int(y * h))) for x, y in trail]
                for i in range(1, len(pts)):
                    alpha = i / len(pts)
                    color = COLOR_GLOW if pinching else COLOR_ACCENT
                    thick = max(1, int(alpha * 4))
                    cv2.line(frame, pts[i - 1], pts[i], color, thick, cv2.LINE_AA)

            # Draw cursor ring
            cx, cy = int(tip.x * w), int(tip.y * h)
            proximity = max(0.0, min(1.0, 1.0 - p_dist / 0.60))

            if pinching:
                # Target glow circles
                for layers in range(4, 0, -1):
                    r_g = 12 + (4 - layers) * 5
                    alph = 0.10 * layers / 4
                    overlay = frame.copy()
                    cv2.circle(overlay, (cx, cy), r_g, COLOR_GLOW, -1)
                    cv2.addWeighted(overlay, alph, frame, 1.0 - alph, 0, frame)
                cv2.circle(frame, (cx, cy), 12, COLOR_GLOW, -1)
                cv2.circle(frame, (cx, cy), 16, COLOR_ACCENT, 2, cv2.LINE_AA)
            else:
                r = int(8 + proximity * 9)
                color = tuple(int(a + (b - a) * proximity) for a, b in zip(COLOR_INACTIVE, COLOR_ACCENT))
                thick = 1 + int(proximity * 2)
                cv2.circle(frame, (cx, cy), r, color, thick, cv2.LINE_AA)
                cv2.circle(frame, (cx, cy), 3, color, -1)

    def _draw_chord_overlay(self, frame, d, w, h):
        rad_px = int(h * WHEEL_RADIUS_RATIO)
        
        # Left wheel - root notes
        self._draw_wheel(frame, d["left_wheel_center"][0], d["left_wheel_center"][1], rad_px,
                         ROOT_NOTES, d["active_left_sector"], d["left_pinching"], "ROOT NOTE",
                         d["pulse_trigger_time"], d["left_locked"])
        
        # Right wheel - chord qualities
        self._draw_wheel(frame, d["right_wheel_center"][0], d["right_wheel_center"][1], rad_px,
                         CHORD_QUALITIES, d["active_right_sector"], d["right_pinching"], "CHORD TYPE",
                         locked_sec=d["right_locked"])

        # Draw pointing lines
        if d["left_tip_pos"]:
            self._draw_pointer_line(frame, d["left_wheel_center"][0], d["left_wheel_center"][1],
                                    d["left_tip_pos"], rad_px, w, h, d["left_pinching"])
        if d["right_tip_pos"]:
            self._draw_pointer_line(frame, d["right_wheel_center"][0], d["right_wheel_center"][1],
                                    d["right_tip_pos"], rad_px, w, h, d["right_pinching"])

        # Bottom Chord display Banner
        self._draw_chord_banner(frame, d["root_label"], d["quality_label"], d["left_pinching"], w, h)

    def _draw_wheel(self, frame, cx_norm, cy_norm, radius_px, labels, active_sec, pinching, title, pulse_t=0.0, locked_sec=None):
        h, w = frame.shape[:2]
        cx, cy = int(cx_norm * w), int(cy_norm * h)
        n = len(labels)
        sec_deg = 360.0 / n

        # Outer orbit ring
        cv2.circle(frame, (cx, cy), radius_px + 8, COLOR_INACTIVE, 1, cv2.LINE_AA)

        for i in range(n):
            start_a = -90 + i * sec_deg - sec_deg / 2
            end_a = start_a + sec_deg - 1.5
            is_locked = (locked_sec is not None and i == locked_sec)

            if is_locked:
                color = COLOR_ACTIVE
                alpha = 0.45
                overlay = frame.copy()
                cv2.ellipse(overlay, (cx, cy), (radius_px + 4, radius_px + 4), 0, start_a, end_a, color, 4, cv2.LINE_AA)
                cv2.ellipse(overlay, (cx, cy), (radius_px, radius_px), 0, start_a, end_a, color, -1)
                cv2.addWeighted(overlay, alpha, frame, 1 - alpha, 0, frame)
            elif i == active_sec:
                color = COLOR_PINCH if pinching else COLOR_HOVER
                alpha = 0.40 if pinching else 0.25
                overlay = frame.copy()
                cv2.ellipse(overlay, (cx, cy), (radius_px + 4, radius_px + 4), 0, start_a, end_a, color, 3, cv2.LINE_AA)
                cv2.ellipse(overlay, (cx, cy), (radius_px, radius_px), 0, start_a, end_a, color, -1)
                cv2.addWeighted(overlay, alpha, frame, 1 - alpha, 0, frame)
            else:
                color = COLOR_INACTIVE
                alpha = 0.15
                overlay = frame.copy()
                cv2.ellipse(overlay, (cx, cy), (radius_px, radius_px), 0, start_a, end_a, color, -1)
                cv2.addWeighted(overlay, alpha, frame, 1 - alpha, 0, frame)

            # Borders
            cv2.ellipse(frame, (cx, cy), (radius_px, radius_px), 0, start_a, end_a, (60, 56, 52), 1, cv2.LINE_AA)

            # Labels placement
            mid_rad = math.radians(start_a + sec_deg / 2)
            lx = int(cx + radius_px * 0.68 * math.cos(mid_rad))
            ly = int(cy + radius_px * 0.68 * math.sin(mid_rad))

            lbl = labels[i]
            scale = 0.58 if len(lbl) <= 3 else 0.46
            txt_c = COLOR_ACTIVE if is_locked else (COLOR_TEXT if i == active_sec else COLOR_DIM_TEXT)
            thick = 2 if (i == active_sec or is_locked) else 1

            (tw, th), _ = cv2.getTextSize(lbl, cv2.FONT_HERSHEY_SIMPLEX, scale, thick)
            cv2.putText(frame, lbl, (lx - tw // 2 + 1, ly + th // 2 + 1), cv2.FONT_HERSHEY_SIMPLEX, scale, (10, 10, 15), thick, cv2.LINE_AA)
            cv2.putText(frame, lbl, (lx - tw // 2, ly + th // 2), cv2.FONT_HERSHEY_SIMPLEX, scale, txt_c, thick, cv2.LINE_AA)

        # Center hub
        hub_r = int(radius_px * 0.22)
        cur_c = COLOR_PINCH if pinching else COLOR_HOVER
        hub_c = COLOR_ACTIVE if locked_sec is not None else cur_c
        cv2.circle(frame, (cx, cy), hub_r, hub_c, 1, cv2.LINE_AA)
        cv2.circle(frame, (cx, cy), int(hub_r * 0.75), (28, 24, 22), -1)

        if locked_sec is not None:
            # draw lock padlock icon
            cv2.ellipse(frame, (cx, cy - 1), (3, 4), 180, 0, 180, COLOR_ACTIVE, 1, cv2.LINE_AA)
            cv2.rectangle(frame, (cx - 5, cy - 1), (cx + 5, cy + 5), COLOR_ACTIVE, -1)
        else:
            cv2.circle(frame, (cx, cy), int(hub_r * 0.35), cur_c if pinching else (80, 75, 70), -1)

        # Draw active pulse triggers ripple
        if pulse_t > 0.0:
            elapsed = time.perf_counter() - pulse_t
            if elapsed < 0.5:
                progress = elapsed / 0.5
                ripple_r = int(radius_px + progress * 70)
                alpha = (1.0 - progress) * 0.7
                overlay = frame.copy()
                cv2.circle(overlay, (cx, cy), ripple_r, COLOR_PINCH, 2, cv2.LINE_AA)
                cv2.circle(overlay, (cx, cy), ripple_r + 4, COLOR_PINCH, 1, cv2.LINE_AA)
                cv2.addWeighted(overlay, alpha, frame, 1.0 - alpha, 0, frame)

        # Title capsule
        (tw, th), _ = cv2.getTextSize(title, cv2.FONT_HERSHEY_SIMPLEX, 0.48, 1)
        tx1, ty1 = cx - tw // 2 - 10, cy + radius_px + 22
        tx2, ty2 = cx + tw // 2 + 10, cy + radius_px + 42
        draw_rounded_rect(frame, (tx1, ty1), (tx2, ty2), (32, 28, 24), -1, radius=6)
        draw_rounded_rect(frame, (tx1, ty1), (tx2, ty2), COLOR_INACTIVE, 1, radius=6)
        cv2.putText(frame, title, (cx - tw // 2, cy + radius_px + 36), cv2.FONT_HERSHEY_SIMPLEX, 0.48, COLOR_TEXT, 1, cv2.LINE_AA)

    def _draw_pointer_line(self, frame, cx_norm, cy_norm, tip_norm, radius_px, w, h, pinching):
        cx, cy = int(cx_norm * w), int(cy_norm * h)
        tx, ty = int(tip_norm[0] * w), int(tip_norm[1] * h)
        color = COLOR_PINCH if pinching else COLOR_HOVER

        overlay = frame.copy()
        cv2.line(overlay, (cx, cy), (tx, ty), color, 5, cv2.LINE_AA)
        cv2.addWeighted(overlay, 0.22, frame, 0.78, 0, frame)

        cv2.line(frame, (cx, cy), (tx, ty), COLOR_TEXT if not pinching else COLOR_PINCH, 1, cv2.LINE_AA)

        dot_c = COLOR_PINCH if pinching else COLOR_TEXT
        cv2.circle(frame, (tx, ty), 4, dot_c, -1)

        ring_r = 10 if pinching else 15
        cv2.circle(frame, (tx, ty), ring_r, dot_c, 1, cv2.LINE_AA)

        tick = 4
        cv2.line(frame, (tx, ty - ring_r), (tx, ty - ring_r - tick), dot_c, 1, cv2.LINE_AA)
        cv2.line(frame, (tx, ty + ring_r), (tx, ty + ring_r + tick), dot_c, 1, cv2.LINE_AA)
        cv2.line(frame, (tx - ring_r, ty), (tx - ring_r - tick, ty), dot_c, 1, cv2.LINE_AA)
        cv2.line(frame, (tx + ring_r, ty), (tx + ring_r + tick, ty), dot_c, 1, cv2.LINE_AA)

    def _draw_chord_banner(self, frame, root, quality, pinching, w, h):
        card_w, card_h = 360, 78
        x1, y1 = (w - card_w) // 2, h - card_h - 22
        x2, y2 = x1 + card_w, y1 + card_h
        
        overlay = frame.copy()
        draw_rounded_rect(overlay, (x1, y1), (x2, y2), COLOR_BG_BAR, -1, radius=12)
        border_c = COLOR_PINCH if pinching else COLOR_INACTIVE
        border_t = 2 if pinching else 1
        draw_rounded_rect(overlay, (x1, y1), (x2, y2), border_c, border_t, radius=12)
        cv2.addWeighted(overlay, 0.85, frame, 0.15, 0, frame)

        font = cv2.FONT_HERSHEY_SIMPLEX
        chord_str = f"{root} {quality}"

        if pinching:
            state_str = "ACTIVE CHORD"
            state_c = COLOR_PINCH
        else:
            state_str = "READY CHORD"
            state_c = COLOR_DIM_TEXT

        cv2.putText(frame, state_str, (x1 + 18, y1 + 25), font, 0.42, state_c, 1, cv2.LINE_AA)
        
        if pinching:
            (sw, _), _ = cv2.getTextSize(state_str, font, 0.42, 1)
            cv2.circle(frame, (x1 + 18 + sw + 10, y1 + 20), 4, COLOR_ACTIVE, -1, cv2.LINE_AA)

        cv2.putText(frame, chord_str, (x1 + 18, y1 + 60), font, 1.1, COLOR_TEXT, 2, cv2.LINE_AA)

        if not pinching:
            prompt = "Pinch Left to Pulse"
            (pw, _), _ = cv2.getTextSize(prompt, font, 0.42, 1)
            cv2.putText(frame, prompt, (x2 - pw - 18, y1 + 25), font, 0.42, COLOR_DIM_TEXT, 1, cv2.LINE_AA)

    def _draw_keyboard_overlay(self, frame, d, w, h):
        # Draw translucent stage background
        panel_y1 = d["keys"][0]["rect"][1] - 18
        panel_y2 = d["keys"][0]["rect"][3] + 18
        overlay = frame.copy()
        cv2.rectangle(overlay, (0, panel_y1), (w, panel_y2), (8, 6, 14), -1)
        cv2.addWeighted(overlay, 0.20, frame, 0.80, 0, frame)
        cv2.line(frame, (0, panel_y1), (w, panel_y1), COLOR_ACCENT, 2)

        # ── Draw White Keys ───────────────────────────────────────────────────
        for key in d["keys"]:
            if key["is_black"]:
                continue
            x1, y1, x2, y2 = key["rect"]
            midi = key["midi"]

            if midi in d["pressed_midis"]:
                color = C_WHITE_PRESSED
                border = COLOR_GLOW
                bw = 2
                alpha = 0.72
            elif midi in d["hover_midis"]:
                color = C_WHITE_HOVER
                border = (120, 180, 140)
                bw = 1
                alpha = 0.35
            else:
                color = C_WHITE_KEY
                border = (160, 155, 145)
                bw = 1
                alpha = 0.20

            overlay = frame.copy()
            cv2.rectangle(overlay, (x1, y1), (x2 - 1, y2), color, -1)
            cv2.addWeighted(overlay, alpha, frame, 1 - alpha, 0, frame)
            cv2.rectangle(frame, (x1, y1), (x2 - 1, y2), border, bw)

            if midi in d["pressed_midis"]:
                overlay = frame.copy()
                cv2.rectangle(overlay, (x1, y1), (x2 - 1, y2), COLOR_GLOW, -1)
                cv2.addWeighted(overlay, 0.30, frame, 0.70, 0, frame)

            # Labels for C keys
            if key["name"] == "C":
                lbl = key["display"]
                (tw, th), _ = cv2.getTextSize(lbl, cv2.FONT_HERSHEY_SIMPLEX, 0.42, 1)
                cv2.putText(frame, lbl, (x1 + (x2 - x1 - tw) // 2, y2 - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.42, C_LABEL_WHITE, 1, cv2.LINE_AA)

        # ── Draw Black Keys ───────────────────────────────────────────────────
        for key in d["keys"]:
            if not key["is_black"]:
                continue
            x1, y1, x2, y2 = key["rect"]
            midi = key["midi"]

            if midi in d["pressed_midis"]:
                color = C_BLACK_PRESSED
                border = COLOR_GLOW
                bw = 2
                alpha = 0.80
            elif midi in d["hover_midis"]:
                color = C_BLACK_HOVER
                border = (60, 120, 80)
                bw = 1
                alpha = 0.45
            else:
                color = C_BLACK_KEY
                border = (50, 48, 55)
                bw = 1
                alpha = 0.20

            overlay = frame.copy()
            cv2.rectangle(overlay, (x1, y1), (x2, y2), color, -1)
            cv2.addWeighted(overlay, alpha, frame, 1 - alpha, 0, frame)

            top_color = tuple(min(255, c + 35) for c in color)
            ov2 = frame.copy()
            cv2.rectangle(ov2, (x1, y1), (x2, y1 + 18), top_color, -1)
            cv2.addWeighted(ov2, alpha * 0.6, frame, 1 - alpha * 0.6, 0, frame)

            cv2.rectangle(frame, (x1, y1), (x2, y2), border, bw)

            if midi in d["pressed_midis"]:
                overlay = frame.copy()
                cv2.rectangle(overlay, (x1, y1), (x2, y2), COLOR_GLOW, -1)
                cv2.addWeighted(overlay, 0.35, frame, 0.65, 0, frame)


        # ── Keyboard instrument selector overlay ──────────────────────────────
        self._draw_keyboard_instrument_badge(frame, d["instrument"], d["octave_shift"], w, h)

    def _draw_keyboard_instrument_badge(self, frame, current_instr, octave_shift, w, h):
        y1 = KEYBOARD_Y - 60
        pill_w, pill_h = 130, 26
        x1 = (w - pill_w) // 2
        x2 = x1 + pill_w
        
        # Transparent backer
        overlay = frame.copy()
        cv2.rectangle(overlay, (x1, y1), (x2, y1 + pill_h), COLOR_BG_BAR, -1)
        cv2.rectangle(overlay, (x1, y1), (x2, y1 + pill_h), COLOR_ACCENT, 1)
        cv2.addWeighted(overlay, 0.85, frame, 0.15, 0, frame)

        # Label
        lbl = f"{current_instr.upper()} | OCT {octave_shift:+d}"
        (tw, th), _ = cv2.getTextSize(lbl, cv2.FONT_HERSHEY_SIMPLEX, 0.40, 1)
        cv2.putText(frame, lbl, (x1 + (pill_w - tw) // 2, y1 + (pill_h + th) // 2), cv2.FONT_HERSHEY_SIMPLEX, 0.40, COLOR_TEXT, 1, cv2.LINE_AA)

    def _draw_drum_overlay(self, frame, d, w, h):
        now = time.perf_counter()
        
        for pad in d["pads"]:
            idx = pad["idx"]
            x1, y1, x2, y2 = pad["x1"], pad["y1"], pad["x2"], pad["y2"]
            base_color = PAD_COLORS[idx]

            hit_age = now - d["hit_times"].get(idx, -99.0)
            is_hit = hit_age < 0.12 # Hit flash duration
            is_hover = idx in d["hover_idxs"]

            # Background fill
            if is_hit:
                flash_t = 1.0 - hit_age / 0.12
                col = tuple(int(b + (255 - b) * flash_t) for b in base_color)
                alpha = 0.85
                
                # Emanating glows
                for layer in range(4, 0, -1):
                    pad_dist = layer * 4
                    ov = frame.copy()
                    cv2.rectangle(ov, (x1 - pad_dist, y1 - pad_dist), (x2 + pad_dist, y2 + pad_dist), col, -1)
                    cv2.addWeighted(ov, 0.08 * layer / 4, frame, 1.0 - (0.08 * layer / 4), 0, frame)
                
                overlay = frame.copy()
                cv2.rectangle(overlay, (x1, y1), (x2, y2), col, -1)
                cv2.addWeighted(overlay, alpha, frame, 1.0 - alpha, 0, frame)
            elif is_hover:
                col = tuple(min(255, c + 40) for c in base_color)
                alpha = 0.55
                overlay = frame.copy()
                cv2.rectangle(overlay, (x1, y1), (x2, y2), col, -1)
                cv2.addWeighted(overlay, alpha, frame, 1.0 - alpha, 0, frame)
            else:
                idle_col = tuple(int(28 * 0.4 + base_color[i] * 0.6) for i in range(3))
                overlay = frame.copy()
                cv2.rectangle(overlay, (x1, y1), (x2, y2), idle_col, -1)
                cv2.addWeighted(overlay, 0.55, frame, 0.45, 0, frame)

            # Border
            border_col = COLOR_GLOW if is_hit else (tuple(min(255, c + 60) for c in base_color) if is_hover else COLOR_INACTIVE)
            border_thick = 3 if is_hit else (2 if is_hover else 1)
            cv2.rectangle(frame, (x1, y1), (x2, y2), border_col, border_thick)

            # Badge labels
            cv2.putText(frame, str(idx + 1), (x1 + 10, y1 + 28), cv2.FONT_HERSHEY_SIMPLEX, 0.70, COLOR_GLOW if is_hit else COLOR_DIM_TEXT, 2, cv2.LINE_AA)

            # Pad name text
            font_scale = 0.72
            (tw, th), _ = cv2.getTextSize(pad["name"], cv2.FONT_HERSHEY_SIMPLEX, font_scale, 2)
            cv2.putText(frame, pad["name"], (x1 + (PAD_W - tw) // 2, y1 + (PAD_H + th) // 2), cv2.FONT_HERSHEY_SIMPLEX, font_scale, COLOR_GLOW if is_hit else COLOR_TEXT, 2, cv2.LINE_AA)

            # Ripple trigger ring
            if is_hit:
                progress = hit_age / 0.12
                ring_r = int(PAD_W * 0.35 * progress * 3)
                if ring_r < PAD_W:
                    ov = frame.copy()
                    cv2.circle(ov, (pad["cx"], pad["cy"]), ring_r, COLOR_GLOW, 2)
                    cv2.addWeighted(ov, (1.0 - progress) * 0.4, frame, 1.0 - ((1.0 - progress) * 0.4), 0, frame)

    def _draw_global_metronome_hud(self, frame, fps, w, h):
        """Draw a metronome and feedback bar at the top of the frame."""
        metro = self.app_state["metronome"]
        looper = self.app_state["looper"]
        
        bpm = metro.get_bpm()
        beat_idx = metro.last_beat_idx
        beat_time = metro.last_beat_time
        muted = metro.is_muted()
        
        now = time.perf_counter()
        beat_age = now - beat_time
        beat_dur = 60.0 / bpm

        # Top metronome header panel
        bar_h = 50
        cv2.rectangle(frame, (0, 0), (w, bar_h), (12, 10, 20), -1)
        cv2.line(frame, (0, bar_h), (w, bar_h), (40, 36, 52), 1)

        # ── 8 Step Sequencer Indicators ───────────────────────────────────────
        pad_x = 120
        total_w = w - 2 * pad_x
        step_w = total_w // 8
        step_h = 24
        step_y = (bar_h - step_h) // 2

        for i in range(8):
            x1 = pad_x + i * step_w + 4
            x2 = x1 + step_w - 8
            y1 = step_y
            y2 = step_y + step_h

            is_active = (i == beat_idx)
            is_downbeat = (i == 0)
            pulse = max(0.0, 1.0 - beat_age / (beat_dur * 0.5)) if is_active else 0.0

            if is_active and pulse > 0:
                base = COLOR_ACTIVE if is_downbeat else COLOR_ACCENT
                col = tuple(int(b * (0.5 + 0.5 * pulse)) for b in base)
                
                # Blend active
                overlay = frame.copy()
                cv2.rectangle(overlay, (x1, y1), (x2, y2), col, -1)
                cv2.addWeighted(overlay, 0.55 + 0.45 * pulse, frame, 1.0 - (0.55 + 0.45 * pulse), 0, frame)
            else:
                col = tuple(int(c * 0.6) for c in (COLOR_ACTIVE if is_downbeat else COLOR_INACTIVE))
                overlay = frame.copy()
                cv2.rectangle(overlay, (x1, y1), (x2, y2), col, -1)
                cv2.addWeighted(overlay, 0.75, frame, 0.25, 0, frame)

            cv2.rectangle(frame, (x1, y1), (x2, y2), COLOR_ACTIVE if is_downbeat else (60, 56, 75), 1)

            # Label beats
            lbl = str(i + 1)
            (lw, lh), _ = cv2.getTextSize(lbl, cv2.FONT_HERSHEY_SIMPLEX, 0.40, 1)
            cv2.putText(frame, lbl, (x1 + (step_w - 8 - lw) // 2, y2 - 6), cv2.FONT_HERSHEY_SIMPLEX, 0.40, COLOR_TEXT, 1, cv2.LINE_AA)

        # ── Left: DAW Status & Quantize ───────────────────────────────────────
        mode_str = f"MODE: {self.app_state['mode']}"
        cv2.putText(frame, mode_str, (12, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.50, COLOR_ACCENT, 2, cv2.LINE_AA)

        # ── Right: Arm / Recording Count-in feedback ─────────────────────────
        status_text = "READY"
        status_color = COLOR_TEXT
        
        # Check if any track is recording or counting down
        countdown = looper.count_in_remaining
        active_rec = any(t.is_recording for t in looper.tracks)
        armed_any = any(t.is_armed for t in looper.tracks)
        
        if countdown > 0:
            status_text = f"REC IN {countdown}..."
            status_color = COLOR_PINCH
        elif active_rec:
            status_text = "● RECORDING"
            status_color = (0, 0, 255) # Red in BGR
        elif armed_any:
            status_text = "ARMED"
            status_color = COLOR_HOVER

        (sw, _), _ = cv2.getTextSize(status_text, cv2.FONT_HERSHEY_SIMPLEX, 0.50, 2)
        cv2.putText(frame, status_text, (w - sw - 12, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.50, status_color, 2, cv2.LINE_AA)
