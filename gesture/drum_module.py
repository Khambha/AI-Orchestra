# gesture/drum_module.py
# Gesture Drum Pad Module - maps hands to 8 virtual drum pads and triggers drum sounds

import time
from models.config import (
    PAD_W, PAD_H, PAD_GAP, PAD_MARGIN, PAD_TOP_Y,
    FRAME_WIDTH, FRAME_HEIGHT, RETRIGGER_MS
)

PAD_NAMES = ["KICK", "SNARE", "HI-HAT", "OPEN HH", "CLAP", "TOM", "COWBELL", "CRASH"]

def build_pad_rects(frame_w: int = FRAME_WIDTH, frame_h: int = FRAME_HEIGHT) -> list[dict]:
    pads = []
    step_x = PAD_W + PAD_GAP
    step_y = PAD_H + PAD_GAP

    group_w = 2 * PAD_W + PAD_GAP
    gap_between = frame_w - 2 * PAD_MARGIN - 2 * group_w

    left_x = PAD_MARGIN
    right_x = PAD_MARGIN + group_w + gap_between

    for group, gx in enumerate([left_x, right_x]):
        for row in range(2):
            for col in range(2):
                idx = group * 4 + row * 2 + col
                x1 = gx + col * step_x
                y1 = PAD_TOP_Y + row * step_y
                x2 = x1 + PAD_W
                y2 = y1 + PAD_H
                pads.append({
                    "idx": idx,
                    "x1": x1,
                    "y1": y1,
                    "x2": x2,
                    "y2": y2,
                    "cx": (x1 + x2) // 2,
                    "cy": (y1 + y2) // 2,
                    "name": PAD_NAMES[idx]
                })
    return pads

def hit_test(pads: list[dict], nx: float, ny: float, frame_w: int, frame_h: int) -> dict | None:
    px = int(nx * frame_w)
    py = int(ny * frame_h)
    for pad in pads:
        if pad["x1"] <= px <= pad["x2"] and pad["y1"] <= py <= pad["y2"]:
            return pad
    return None

class DrumGestureModule:
    def __init__(self, audio_engine):
        self.audio_engine = audio_engine
        self.pads = build_pad_rects(FRAME_WIDTH, FRAME_HEIGHT)
        
        # Debounce and lock states per hand slot (0=left hand, 1=right hand)
        self.slot_state = {
            0: {
                "locked_pad": None,
                "last_pad": None,
                "last_hit_t": 0.0,
                "was_pinching": False,
            },
            1: {
                "locked_pad": None,
                "last_pad": None,
                "last_hit_t": 0.0,
                "was_pinching": False,
            }
        }
        self.hit_times = {}

    def update(self, hands: list, w_img: int, h_img: int) -> dict:
        """
        Process the list of HandState objects.
        Returns a dict of state variables for rendering.
        """
        present_slots = {hand.id for hand in hands}
        hover_idxs = set()
        active_pad_names = []
        now = time.perf_counter()

        for hand in hands:
            tip = hand.tips["index"]
            slot = hand.id
            ss = self.slot_state[slot]

            pinching = tip.pinching
            was_pinching = ss["was_pinching"]

            # ── Pinch Start: Trigger Drum Hit (use RAW x, y to skip EMA latency!) ──────
            if pinching and not was_pinching:
                hit = hit_test(self.pads, tip.raw_x, tip.raw_y, w_img, h_img)
                if hit:
                    idx = hit["idx"]
                    too_soon = (idx == ss["last_pad"] and
                                (now - ss["last_hit_t"]) * 1000.0 < RETRIGGER_MS)
                    if not too_soon:
                        self.audio_engine.drum_hit(idx)
                        self.hit_times[idx] = now
                        ss["locked_pad"] = idx
                        ss["last_pad"] = idx
                        ss["last_hit_t"] = now
                        active_pad_names.append(PAD_NAMES[idx])

            # ── Pinch Held ────────────────────────────────────────────────────
            elif pinching and was_pinching:
                if ss["locked_pad"] is not None:
                    active_pad_names.append(PAD_NAMES[ss["locked_pad"]])

            # ── Pinch Released ────────────────────────────────────────────────
            elif not pinching and was_pinching:
                ss["locked_pad"] = None

            # ── Hovering ──────────────────────────────────────────────────────
            else:
                hit = hit_test(self.pads, tip.x, tip.y, w_img, h_img)
                if hit:
                    hover_idxs.add(hit["idx"])

            ss["was_pinching"] = pinching

        # Reset states for slots corresponding to hands that disappeared
        for slot in [0, 1]:
            if slot not in present_slots:
                self.slot_state[slot]["locked_pad"] = None
                self.slot_state[slot]["was_pinching"] = False

        return {
            "pads": self.pads,
            "hit_times": self.hit_times,
            "hover_idxs": hover_idxs,
            "active_pad_names": active_pad_names
        }

    def reset(self):
        """Reset drum pad modules states."""
        for slot in [0, 1]:
            ss = self.slot_state[slot]
            ss["locked_pad"] = None
            ss["was_pinching"] = False
        self.hit_times.clear()
