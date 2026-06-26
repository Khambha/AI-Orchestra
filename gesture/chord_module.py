# gesture/chord_module.py
# Gesture Chord Module - interprets hand positions into root note and chord quality wheels

import math
import time
from models.config import (
    LEFT_WHEEL_CENTER, RIGHT_WHEEL_CENTER, WHEEL_RADIUS_RATIO,
    PINCH_THRESHOLD_LEFT, PINCH_RELEASE_LEFT,
    PINCH_THRESHOLD_RIGHT, PINCH_RELEASE_RIGHT
)

ROOT_NOTES = ["C", "D", "E", "F", "G", "A", "B"]
CHORD_QUALITIES = ["maj", "min", "dom7", "maj7", "min7", "sus2", "sus4", "dim", "aug"]

def _angle_clockwise_from_top(cx, cy, tx, ty) -> float:
    """0 = top, clockwise."""
    dx, dy = tx - cx, ty - cy
    return (math.degrees(math.atan2(dy, dx)) + 90) % 360

def _sector_from_angle(angle: float, n: int) -> int:
    sector_deg = 360.0 / n
    return int((angle + sector_deg / 2) % 360 / sector_deg) % n

class ChordGestureModule:
    def __init__(self, audio_engine):
        self.audio_engine = audio_engine
        
        # State tracking
        self.left_locked = None
        self.right_locked = None
        self.prev_left_pinching = False
        self.pulse_trigger_time = 0.0
        self.last_chord_id = None
        self.octave = 4

    def update(self, hands: list, w_img: int, h_img: int) -> dict:
        """
        Process the list of HandState objects.
        Returns a dictionary with state variables needed for rendering.
        """
        # Assign screen side to hand objects based on wrist position on screen
        left_ws = None
        right_ws = None

        # Check raw hands, sort by wrist position
        sorted_hands = sorted(hands, key=lambda hand: hand.wrist_x)
        if len(sorted_hands) == 1:
            if sorted_hands[0].wrist_x < 0.5:
                left_ws = sorted_hands[0]
            else:
                right_ws = sorted_hands[0]
        elif len(sorted_hands) >= 2:
            left_ws = sorted_hands[0]
            right_ws = sorted_hands[1]

        # Resolve left hand sector and locking
        left_pinching = False
        active_left_sector = 0
        left_tip_pos = None

        if left_ws:
            tip = left_ws.tips["index"]
            left_tip_pos = (tip.x, tip.y)
            dist_to_center = math.hypot(tip.x - LEFT_WHEEL_CENTER[0],
                                        tip.y - LEFT_WHEEL_CENTER[1])
            left_pinching = tip.pinching
            
            angle = _angle_clockwise_from_top(LEFT_WHEEL_CENTER[0], LEFT_WHEEL_CENTER[1], tip.x, tip.y)
            n_left = len(ROOT_NOTES)
            current_sector = _sector_from_angle(angle, n_left)

            active_left_sector = current_sector
        else:
            active_left_sector = 0

        # Resolve right hand sector and locking
        right_pinching = False
        active_right_sector = 0
        right_tip_pos = None

        if right_ws:
            tip = right_ws.tips["index"]
            right_tip_pos = (tip.x, tip.y)
            dist_to_center = math.hypot(tip.x - RIGHT_WHEEL_CENTER[0],
                                        tip.y - RIGHT_WHEEL_CENTER[1])
            right_pinching = tip.pinching
            
            angle = _angle_clockwise_from_top(RIGHT_WHEEL_CENTER[0], RIGHT_WHEEL_CENTER[1], tip.x, tip.y)
            n_right = len(CHORD_QUALITIES)
            current_sector = _sector_from_angle(angle, n_right)

            if right_pinching:
                # If pinching near the center, lock the sector
                if dist_to_center < 0.055:
                    self.right_locked = current_sector
                else:
                    if self.right_locked is not None and current_sector != self.right_locked:
                        self.right_locked = None
            
            active_right_sector = self.right_locked if self.right_locked is not None else current_sector
        else:
            active_right_sector = self.right_locked if self.right_locked is not None else 0

        # Retrieve selected root and quality
        root_label = ROOT_NOTES[active_left_sector]
        quality_label = CHORD_QUALITIES[active_right_sector]
        chord_id = f"{root_label}_{quality_label}_{self.octave}"

        # ── Trigger Audio ─────────────────────────────────────────────────────
        if left_pinching and not self.prev_left_pinching:
            # Trigger chord
            self.audio_engine.chord_on(root_label, quality_label, self.octave)
            self.last_chord_id = chord_id
            self.pulse_trigger_time = time.perf_counter()
            print(f"[CHORD] Trigger: {root_label} {quality_label}")

        elif not left_pinching and self.prev_left_pinching:
            # Stopped pinching - release
            self.audio_engine.chord_off()
            self.last_chord_id = None

        elif left_pinching and chord_id != self.last_chord_id:
            # Sector changed while pinching - retrigger chord
            self.audio_engine.chord_on(root_label, quality_label, self.octave)
            self.last_chord_id = chord_id
            self.pulse_trigger_time = time.perf_counter()
            print(f"[CHORD] Retrigger: {root_label} {quality_label}")

        self.prev_left_pinching = left_pinching

        return {
            "left_wheel_center": LEFT_WHEEL_CENTER,
            "right_wheel_center": RIGHT_WHEEL_CENTER,
            "active_left_sector": active_left_sector,
            "active_right_sector": active_right_sector,
            "left_pinching": left_pinching,
            "right_pinching": right_pinching,
            "left_locked": self.left_locked,
            "right_locked": self.right_locked,
            "root_label": root_label,
            "quality_label": quality_label,
            "left_tip_pos": left_tip_pos,
            "right_tip_pos": right_tip_pos,
            "pulse_trigger_time": self.pulse_trigger_time,
            "octave": self.octave
        }

    def reset(self):
        """Release any active audio triggers."""
        self.left_locked = None
        self.right_locked = None
        if self.prev_left_pinching:
            self.audio_engine.chord_off()
        self.prev_left_pinching = False
        self.last_chord_id = None
