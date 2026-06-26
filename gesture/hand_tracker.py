# gesture/hand_tracker.py
# Unified hand tracking module utilizing MediaPipe

import mediapipe as mp
import cv2
import numpy as np
from dataclasses import dataclass
from collections import deque
from models.config import (
    MP_MAX_HANDS, MP_MIN_DETECTION_CONFIDENCE, MP_MIN_TRACKING_CONFIDENCE,
    PINCH_THRESHOLD_REL, PINCH_RELEASE_HYSTERESIS_REL, EMA_ALPHA, TRAIL_MAX_LEN
)

mp_hands = mp.solutions.hands
THUMB_TIP = 4
INDEX_TIP = 8
MIDDLE_TIP = 12
RING_TIP = 16
PINKY_TIP = 20
MIDDLE_MCP = 9
WRIST = 0

FINGERS = ["index"]
FINGER_LMS = {
    "index": INDEX_TIP,
}

@dataclass
class FingerTip:
    x: float          # Smoothed normalized x (0.0 to 1.0)
    y: float          # Smoothed normalized y (0.0 to 1.0)
    raw_x: float      # Raw normalized x (0.0 to 1.0)
    raw_y: float      # Raw normalized y (0.0 to 1.0)
    pinching: bool    # Hysteresis pinch flag
    pinch_dist: float # Scale-invariant pinch distance (rel_dist)
    trail: list       # History of smoothed coordinates [(x, y), ...]

@dataclass
class HandState:
    id: int           # 0 = leftmost, 1 = rightmost wrist position on screen
    wrist_x: float    # Raw wrist x coordinate
    tips: dict        # "index" -> FingerTip
    landmarks: object # Raw mediapipe landmarks object

class HandTracker:
    def __init__(self):
        self._mp = mp_hands.Hands(
            static_image_mode=False,
            max_num_hands=MP_MAX_HANDS,
            min_detection_confidence=MP_MIN_DETECTION_CONFIDENCE,
            min_tracking_confidence=MP_MIN_TRACKING_CONFIDENCE,
        )
        self._pinch_state = {0: False, 1: False}
        self._smooth = {
            slot: {finger: None for finger in FINGERS}
            for slot in [0, 1]
        }
        self._trails = {
            slot: {finger: deque(maxlen=TRAIL_MAX_LEN) for finger in FINGERS}
            for slot in [0, 1]
        }

    def process(self, flipped_bgr: np.ndarray) -> list[HandState]:
        """
        Process BGR frame and return list of HandStates sorted left-to-right on screen.
        """
        h_img, w_img = flipped_bgr.shape[:2]
        
        # Downscale for MediaPipe processing to boost performance and eliminate CPU lag
        small_bgr = cv2.resize(flipped_bgr, (640, 360), interpolation=cv2.INTER_NEAREST)
        rgb = cv2.cvtColor(small_bgr, cv2.COLOR_BGR2RGB)
        rgb.flags.writeable = False
        res = self._mp.process(rgb)
        rgb.flags.writeable = True

        raw = []
        if res.multi_hand_landmarks:
            for lm_list in res.multi_hand_landmarks:
                lms = lm_list.landmark
                raw.append({
                    "wrist_x": lms[WRIST].x,
                    "thumb": (lms[THUMB_TIP].x, lms[THUMB_TIP].y),
                    "index": (lms[INDEX_TIP].x, lms[INDEX_TIP].y),
                    "lm_list": lm_list,
                })

        # Sort by wrist x: leftmost wrist -> slot 0, rightmost -> slot 1
        raw.sort(key=lambda h: h["wrist_x"])

        states = []
        for slot, h in enumerate(raw[:2]):
            wlms = h["lm_list"].landmark
            
            # Convert to pixel coordinates to avoid aspect ratio stretching
            wrist_px = (wlms[WRIST].x * w_img, wlms[WRIST].y * h_img)
            mcp_px = (wlms[MIDDLE_MCP].x * w_img, wlms[MIDDLE_MCP].y * h_img)
            tx, ty = h["thumb"]
            thumb_px = (tx * w_img, ty * h_img)

            # Wrist-to-Middle-MCP distance as reference hand scale
            hand_scale = float(np.hypot(wrist_px[0] - mcp_px[0], wrist_px[1] - mcp_px[1]))
            if hand_scale < 1.0:
                hand_scale = 100.0  # Fallback to prevent divide-by-zero

            tips = {}
            for f in FINGERS:
                lm_idx = FINGER_LMS[f]
                ix, iy = wlms[lm_idx].x, wlms[lm_idx].y

                # EMA smoothing on position
                if self._smooth[slot][f] is None:
                    self._smooth[slot][f] = [ix, iy]
                else:
                    sx, sy = self._smooth[slot][f]
                    self._smooth[slot][f] = [
                        EMA_ALPHA * sx + (1.0 - EMA_ALPHA) * ix,
                        EMA_ALPHA * sy + (1.0 - EMA_ALPHA) * iy
                    ]
                six, siy = self._smooth[slot][f]
                self._trails[slot][f].append((six, siy))

                # Pinch is only calculated for index (for chords/drums compatibility)
                if f == "index":
                    index_px = (ix * w_img, iy * h_img)
                    pinch_dist_px = float(np.hypot(thumb_px[0] - index_px[0], thumb_px[1] - index_px[1]))
                    rel_dist = pinch_dist_px / hand_scale

                    prev = self._pinch_state[slot]
                    if not prev and rel_dist < PINCH_THRESHOLD_REL:
                        self._pinch_state[slot] = True
                    elif prev and rel_dist > PINCH_RELEASE_HYSTERESIS_REL:
                        self._pinch_state[slot] = False
                    pinching = self._pinch_state[slot]
                else:
                    pinching = False
                    rel_dist = 0.0

                tips[f] = FingerTip(
                    x=six, y=siy,
                    raw_x=ix, raw_y=iy,
                    pinching=pinching,
                    pinch_dist=rel_dist,
                    trail=list(self._trails[slot][f])
                )

            states.append(HandState(
                id=slot,
                wrist_x=h["wrist_x"],
                tips=tips,
                landmarks=h["lm_list"]
            ))

        # Reset states for slots corresponding to hands that disappeared
        for slot in [0, 1]:
            if slot >= len(states):
                self._pinch_state[slot] = False
                for f in FINGERS:
                    self._smooth[slot][f] = None
                    self._trails[slot][f].clear()

        return states

    def close(self):
        self._mp.close()
