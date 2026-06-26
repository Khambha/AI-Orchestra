# gesture/keyboard_module.py
# Gesture Keyboard Module - maps hands to piano keys and triggers synth notes

import time
from models.config import (
    WHITE_KEY_W, WHITE_KEY_H, BLACK_KEY_W, BLACK_KEY_H,
    KEY_GAP, KEYBOARD_Y, FRAME_WIDTH, FRAME_HEIGHT,
    START_OCTAVE, NUM_OCTAVES
)

NOTE_NAMES   = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
WHITE_NAMES  = ["C", "D", "E", "F", "G", "A", "B"]
WHITE_OFFSETS = [0, 2, 4, 5, 7, 9, 11]
RETRIGGER_MS = 120

def midi_to_freq(midi: int) -> float:
    return 440.0 * (2.0 ** ((midi - 69) / 12.0))

def note_midi(name: str, octave: int) -> int:
    return (octave + 1) * 12 + NOTE_NAMES.index(name)

def build_keyboard_keys(start_octave: int, num_octaves: int) -> list[dict]:
    keys = []
    white_idx = 0
    for oct_off in range(num_octaves):
        octave = start_octave + oct_off
        for wi, wname in enumerate(WHITE_NAMES):
            midi = note_midi(wname, octave)
            keys.append(dict(
                name=wname, octave=octave, midi=midi,
                freq=midi_to_freq(midi),
                is_black=False, white_index=white_idx,
                display=f"{wname}{octave}",
                rect=None
            ))
            white_idx += 1

            if wname in ("C", "D", "F", "G", "A"):
                semi = WHITE_OFFSETS[wi] + 1
                bmidi = (octave + 1) * 12 + semi
                bname = NOTE_NAMES[semi]
                keys.append(dict(
                    name=bname, octave=octave, midi=bmidi,
                    freq=midi_to_freq(bmidi),
                    is_black=True,
                    white_index=white_idx - 1,
                    display=f"{bname}{octave}",
                    rect=None
                ))

    # Top C of last octave
    top_oct = start_octave + num_octaves
    midi = note_midi("C", top_oct)
    keys.append(dict(
        name="C", octave=top_oct, midi=midi,
        freq=midi_to_freq(midi),
        is_black=False, white_index=white_idx,
        display=f"C{top_oct}",
        rect=None
    ))
    return keys

def build_key_rects(keys: list[dict]):
    step = WHITE_KEY_W + KEY_GAP
    y_top = KEYBOARD_Y
    for key in keys:
        if not key["is_black"]:
            wi = key["white_index"]
            x1 = wi * step
            x2 = x1 + WHITE_KEY_W
            y1 = y_top
            y2 = y_top + WHITE_KEY_H
        else:
            wi = key["white_index"]
            x_white_left = wi * step
            x1 = x_white_left + WHITE_KEY_W - BLACK_KEY_W // 2
            x2 = x1 + BLACK_KEY_W
            y1 = y_top
            y2 = y_top + BLACK_KEY_H
        key["rect"] = (x1, y1, x2, y2)

def center_keyboard(keys: list[dict], frame_w: int):
    white_keys = [k for k in keys if not k["is_black"]]
    total_w = len(white_keys) * (WHITE_KEY_W + KEY_GAP) - KEY_GAP
    offset_x = (frame_w - total_w) // 2
    for key in keys:
        x1, y1, x2, y2 = key["rect"]
        key["rect"] = (x1 + offset_x, y1, x2 + offset_x, y2)

def hit_test(keys: list[dict], norm_x: float, norm_y: float, frame_w: int, frame_h: int) -> dict | None:
    px = int(norm_x * frame_w)
    py = int(norm_y * frame_h)

    # Black keys have priority
    for key in keys:
        if not key["is_black"]:
            continue
        x1, y1, x2, y2 = key["rect"]
        if x1 <= px <= x2 and y1 <= py <= y2:
            return key

    # Then white keys
    for key in keys:
        if key["is_black"]:
            continue
        x1, y1, x2, y2 = key["rect"]
        if x1 <= px <= x2 and y1 <= py <= y2:
            return key

    return None


class KeyboardGestureModule:
    def __init__(self, audio_engine):
        self.audio_engine = audio_engine
        self.keys = build_keyboard_keys(START_OCTAVE, NUM_OCTAVES)
        build_key_rects(self.keys)
        center_keyboard(self.keys, FRAME_WIDTH)

        self.octave_shift = 0

        # Tracking state per hand slot (0=left hand, 1=right hand)
        self.hand_state = {
            slot: {
                "locked_midi": None,
                "last_midi": None,
                "last_note_t": 0.0,
                "was_pinching": False,
            }
            for slot in [0, 1]
        }

    def update(self, hands: list, w_img: int, h_img: int) -> dict:
        """
        Process the list of HandState objects.
        Returns a dict of state variables for rendering.
        """
        hover_midis = set()
        pressed_midis = set(self.audio_engine.keyboard_synth.active_midis())
        active_notes = []
        
        present_slots = {hand.id for hand in hands}

        for hand in hands:
            tip = hand.tips["index"]
            slot = hand.id
            hs = self.hand_state[slot]
            now = time.perf_counter()

            pinching = tip.pinching
            was_pinching = hs["was_pinching"]

            # ── Pinch just started ─────────────────────────────────────
            if pinching and not was_pinching:
                hit = hit_test(self.keys, tip.x, tip.y, w_img, h_img)
                if hit:
                    midi = hit["midi"] + self.octave_shift * 12
                    freq = hit["freq"] * (2.0 ** self.octave_shift)
                    # Debounce: skip if same key fired very recently
                    too_soon = (midi == hs["last_midi"] and
                                (now - hs["last_note_t"]) * 1000 < RETRIGGER_MS)
                    if not too_soon:
                        self.audio_engine.note_on(midi, freq)
                        hs["locked_midi"] = midi
                        hs["last_midi"] = midi
                        hs["last_note_t"] = now
                        pressed_midis.add(hit["midi"])
                        active_notes.append(hit["display"])

            # ── Pinch held ────────────────────────────────────────────
            elif pinching and was_pinching:
                if hs["locked_midi"] is not None:
                    # Keep original key sounding — ignore drift to neighbours
                    # Find the visual key for highlight
                    for k in self.keys:
                        if k["midi"] == (hs["locked_midi"] - self.octave_shift * 12):
                            pressed_midis.add(k["midi"])
                            active_notes.append(k["display"])
                            break

            # ── Pinch just released ───────────────────────────────────
            elif not pinching and was_pinching:
                if hs["locked_midi"] is not None:
                    self.audio_engine.note_off(hs["locked_midi"])
                    hs["locked_midi"] = None

            # ── No pinch — hover highlight ────────────────────────────
            else:
                hit = hit_test(self.keys, tip.x, tip.y, w_img, h_img)
                if hit:
                    hover_midis.add(hit["midi"])

            hs["was_pinching"] = pinching

        # Clean up slots that lost tracking
        for slot in [0, 1]:
            if slot not in present_slots:
                hs = self.hand_state[slot]
                if hs["locked_midi"] is not None:
                    self.audio_engine.note_off(hs["locked_midi"])
                    hs["locked_midi"] = None
                    hs["was_pinching"] = False

        return {
            "keys": self.keys,
            "pressed_midis": pressed_midis,
            "hover_midis": hover_midis,
            "active_notes": active_notes,
            "octave_shift": self.octave_shift,
            "instrument": self.audio_engine.keyboard_synth.instrument
        }

    def reset(self):
        """Release all active notes and reset states."""
        self.audio_engine.all_notes_off()
        for slot in [0, 1]:
            hs = self.hand_state[slot]
            hs["locked_midi"] = None
            hs["was_pinching"] = False
