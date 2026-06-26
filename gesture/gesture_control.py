# gesture/gesture_control.py
# Recognizes macro gestures (Thumbs Up, Open Palm, Two-Finger Point) from MediaPipe hand landmarks

import time

class GestureControlModule:
    def __init__(self, looper):
        self.looper = looper
        self.enabled = False
        
        # Cooldown management for macro triggers (prevent double-firing)
        self.last_trigger_time = 0.0
        self.cooldown_duration = 1.5 # seconds
        self.last_detected_gesture = None

    def process_hand_landmarks(self, hand_landmarks) -> str | None:
        """
        Analyze MediaPipe hand landmarks and check for macro gestures.
        Returns the name of the recognized gesture, or None.
        """
        if not self.enabled:
            return None

        now = time.perf_counter()
        if now - self.last_trigger_time < self.cooldown_duration:
            return None

        lms = hand_landmarks.landmark
        
        # Helper to check if a finger is extended
        def is_ext(tip_idx, pip_idx):
            return lms[tip_idx].y < lms[pip_idx].y

        index_ext = is_ext(8, 6)
        middle_ext = is_ext(12, 10)
        ring_ext = is_ext(16, 14)
        pinky_ext = is_ext(20, 18)

        # ── Gesture 1: Thumbs Up (Arm Recording) ──────────────────────────────
        # Thumb is high, others are folded
        thumb_up = lms[4].y < lms[3].y and lms[4].y < lms[2].y
        other_folded = not index_ext and not middle_ext and not ring_ext and not pinky_ext
        
        if thumb_up and other_folded:
            self.last_trigger_time = now
            self.last_detected_gesture = "Thumbs Up"
            self.looper.arm_selected_track()
            print("[GESTURE] Thumbs Up detected: Arming selected track")
            return "Thumbs Up"

        # ── Gesture 2: Open Palm (Toggle Mute) ────────────────────────────────
        # All fingers extended
        if index_ext and middle_ext and ring_ext and pinky_ext:
            self.last_trigger_time = now
            self.last_detected_gesture = "Open Palm"
            self.looper.toggle_mute_selected_track()
            print("[GESTURE] Open Palm detected: Toggling mute on selected track")
            return "Open Palm"

        # ── Gesture 3: Two Finger Point (Select Loop Track) ───────────────────
        # Index and middle extended, ring and pinky folded
        if index_ext and middle_ext and not ring_ext and not pinky_ext:
            self.last_trigger_time = now
            self.last_detected_gesture = "Two Finger Point"
            self.looper.select_next_track()
            print("[GESTURE] Two Finger Point detected: Selecting next track")
            return "Two Finger Point"

        return None
