# audio/metronome.py
# Universal Metronome Engine - manages a precise background thread to keep beat time

import time
import threading

class Metronome:
    def __init__(self, audio_engine):
        self.audio_engine = audio_engine
        self.bpm = 120
        self.muted = False
        self.beats_per_loop = 8
        self.active = False

        # Timing states
        self.start_time = 0.0
        self.last_beat_time = 0.0
        self.beat_idx = -1 # 0 to 7
        self.last_beat_idx = -1
        self.next_beat_time = 0.0

        # Click settings
        self.click_volume = 0.55
        self.lock = threading.Lock()
        self.thread = None

        # Callbacks (e.g. to looper or main window)
        self.beat_callbacks = []

    def set_bpm(self, bpm: int):
        with self.lock:
            self.bpm = max(40, min(240, bpm))

    def get_bpm(self) -> int:
        with self.lock:
            return self.bpm

    def toggle_mute(self) -> bool:
        with self.lock:
            self.muted = not self.muted
            return self.muted

    def is_muted(self) -> bool:
        with self.lock:
            return self.muted

    def set_mute(self, is_muted: bool):
        with self.lock:
            self.muted = is_muted

    def mute(self):
        self.set_mute(True)

    def unmute(self):
        self.set_mute(False)

    def register_beat_callback(self, cb):
        self.beat_callbacks.append(cb)

    def start(self):
        if self.active:
            return
        self.active = True
        self.start_time = time.perf_counter()
        self.next_beat_time = self.start_time
        self.beat_idx = 0
        self.last_beat_time = self.start_time
        
        self.thread = threading.Thread(target=self._run_loop, daemon=True)
        self.thread.start()
        print("[METRONOME] Started at BPM:", self.bpm)

    def stop(self):
        self.active = False
        if self.thread:
            self.thread.join(timeout=0.5)

    def get_current_beat_float(self) -> float:
        """Returns the current beat position as a float (e.g. 2.45 beats)."""
        if not self.active:
            return 0.0
        now = time.perf_counter()
        with self.lock:
            bpm = self.bpm
        return (now - self.start_time) * (bpm / 60.0)

    def _run_loop(self):
        """Tight polling loop for accurate timing clicks."""
        while self.active:
            now = time.perf_counter()
            with self.lock:
                bpm = self.bpm
            beat_duration = 60.0 / bpm

            if now >= self.next_beat_time:
                # Click logic
                if not self.muted:
                    # Pitch high on beat 1 (index 0), low on others
                    is_downbeat = (self.beat_idx == 0)
                    self.audio_engine.play_metro_click(high=is_downbeat, volume=self.click_volume)

                self.last_beat_idx = self.beat_idx
                self.last_beat_time = now

                # Notify listeners
                for cb in self.beat_callbacks:
                    try:
                        cb(self.beat_idx, now)
                    except Exception as e:
                        print("[METRONOME] Callback error:", e)

                # Increment beat index
                self.beat_idx = (self.beat_idx + 1) % self.beats_per_loop
                
                # Align next beat time (avoids compounding drift errors)
                self.next_beat_time += beat_duration

            # Polling resolution: 2 ms is tight enough for 240 BPM (which has 250ms beats)
            time.sleep(0.002)
