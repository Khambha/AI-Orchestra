# audio/looper.py
# Multi-track Looper System - handles recording, quantizing, and playing back MIDI-like loop events

import time
import threading

class LooperTrack:
    def __init__(self, track_idx):
        self.idx = track_idx
        self.events = []           # list of events: {"beat": float, "type": str, "data": dict}
        
        # Track parameters
        self.volume = 1.0          # 0.0 to 1.0
        self.pan = 0.0             # -1.0 (Left) to 1.0 (Right)
        
        # State flags
        self.is_playing = False
        self.is_muted = False
        self.is_solo = False
        self.is_recording = False
        self.is_armed = False      # Armed to record on next loop start
        self.loop_length = 8.0     # 8 beats per loop cycle
        
    def clear(self):
        self.events.clear()
        self.is_playing = False
        self.is_recording = False
        self.is_armed = False

    def has_data(self) -> bool:
        return len(self.events) > 0

class Looper:
    def __init__(self, audio_engine, metronome):
        self.audio_engine = audio_engine
        self.metronome = metronome
        
        # 10 loop tracks
        self.tracks = [LooperTrack(i) for i in range(10)]
        self.selected_track_idx = 0
        
        # Recording sync states
        self.count_in_enabled = True
        self.count_in_remaining = 0
        self.quantization = "None" # "None", "1/4", "1/8", "1/16"
        
        # Playback timing
        self.playback_active = False
        self.playback_thread = None
        self.last_beat_pos = 0.0
        
        # Safe callback flags to prevent feedback loops
        self._playing_events = False
        self.lock = threading.Lock()
        
        # Bind recording listener to audio engine
        self.audio_engine.recording_listener = self._on_audio_event
        
        # Metronome hook for recording boundaries
        self.metronome.register_beat_callback(self._on_metronome_beat)
        
        # General state change notification callback (e.g. to update Tkinter UI safely)
        self.on_state_change = None

    def _notify_state_change(self):
        if self.on_state_change:
            try:
                self.on_state_change()
            except Exception as e:
                print("[LOOPER] UI notify error:", e)

    def start_playback(self):
        if self.playback_active:
            return
        self.playback_active = True
        self.last_beat_pos = self.metronome.get_current_beat_float()
        self.playback_thread = threading.Thread(target=self._playback_loop, daemon=True)
        self.playback_thread.start()
        print("[LOOPER] Playback thread started.")

    def stop_playback(self):
        self.playback_active = False
        if self.playback_thread:
            self.playback_thread.join(timeout=0.5)

    def select_track(self, idx: int):
        if 0 <= idx < 10:
            self.selected_track_idx = idx
            self._notify_state_change()

    def get_selected_track(self) -> LooperTrack:
        return self.tracks[self.selected_track_idx]

    def arm_track(self, idx: int):
        with self.lock:
            if not (0 <= idx < len(self.tracks)):
                return
            
            # Select the track
            self.selected_track_idx = idx
            
            # Un-arm all other tracks
            for i, t in enumerate(self.tracks):
                if i != idx:
                    t.is_armed = False
            
            track = self.tracks[idx]
            if track.is_recording:
                # Stop recording manually
                self._stop_recording_track(track)
            else:
                track.is_armed = not track.is_armed
                if track.is_armed:
                    if self.count_in_enabled:
                        # Align count-in to next beat 0
                        if self.metronome.active:
                            next_beat = self.metronome.beat_idx
                            beats_per_loop = self.metronome.beats_per_loop
                            beats_until = (1 - next_beat) % beats_per_loop
                            if beats_until == 0:
                                beats_until = beats_per_loop
                            if beats_until < 4:
                                beats_until += beats_per_loop
                            self.count_in_remaining = beats_until
                        else:
                            self.count_in_remaining = self.metronome.beats_per_loop + 1
                    else:
                        self.count_in_remaining = 0
                    print(f"[LOOPER] Track {track.idx + 1} armed for recording. Count-in remaining: {self.count_in_remaining}")
                else:
                    self.count_in_remaining = 0
                    print(f"[LOOPER] Track {track.idx + 1} un-armed.")
        self._notify_state_change()

    def arm_selected_track(self):
        self.arm_track(self.selected_track_idx)

    def toggle_mute_selected_track(self):
        track = self.get_selected_track()
        track.is_muted = not track.is_muted
        print(f"[LOOPER] Track {track.idx + 1} muted: {track.is_muted}")
        self._notify_state_change()

    def select_next_track(self):
        self.select_track((self.selected_track_idx + 1) % 10)
        print(f"[LOOPER] Selected Track {self.selected_track_idx + 1}")

    def delete_selected_track_loop(self):
        track = self.get_selected_track()
        track.clear()
        print(f"[LOOPER] Deleted loop on Track {track.idx + 1}")
        self._notify_state_change()

    def undo_record_on_selected_track(self):
        track = self.get_selected_track()
        track.clear()
        print(f"[LOOPER] Undo: cleared Track {track.idx + 1}")
        self._notify_state_change()

    def _on_metronome_beat(self, beat_idx: int, timestamp: float):
        """Called on every metronome beat (0-7). Tracks armed and countdown states."""
        with self.lock:
            # Handle count-in countdown
            if self.count_in_remaining > 0:
                self.count_in_remaining -= 1
                if self.count_in_remaining == 0:
                    # Countdown complete, start recording at the next beat (which is now)
                    self._start_recording_armed_tracks()
                return

            # If metronome wraps to beat 0, evaluate loop boundaries
            if beat_idx == 0:
                # If a track was recording, stop it and start playing
                for track in self.tracks:
                    if track.is_recording:
                        self._stop_recording_track(track)
                    elif track.is_armed and self.count_in_remaining == 0:
                        self._start_recording_track(track)

    def _start_recording_armed_tracks(self):
        for track in self.tracks:
            if track.is_armed:
                self._start_recording_track(track)

    def _start_recording_track(self, track: LooperTrack):
        track.clear()
        track.is_recording = True
        track.is_armed = False
        print(f"[LOOPER] Starting recording on Track {track.idx + 1}")
        self._notify_state_change()

    def _stop_recording_track(self, track: LooperTrack):
        track.is_recording = False
        if len(track.events) > 0:
            track.is_playing = True
        print(f"[LOOPER] Stopped recording on Track {track.idx + 1}. Events recorded: {len(track.events)}")
        self._notify_state_change()

    def _quantize_beat(self, beat: float) -> float:
        if self.quantization == "None":
            return beat
        elif self.quantization == "1/4":
            return round(beat)
        elif self.quantization == "1/8":
            return round(beat * 2) / 2
        elif self.quantization == "1/16":
            return round(beat * 4) / 4
        return beat

    def _on_audio_event(self, event_type: str, data: dict):
        """Listen to real-time events triggered by user gestures."""
        if self._playing_events:
            # Ignore events triggered during playback of recorded loops to prevent infinite echo
            return

        with self.lock:
            for track in self.tracks:
                if track.is_recording:
                    # Calculate loop-relative beat position
                    raw_beat = self.metronome.get_current_beat_float() % track.loop_length
                    quantized_beat = self._quantize_beat(raw_beat)
                    
                    # Wrap quantized beat to prevent boundary glitch (e.g. 8.0 wraps to 0.0)
                    if quantized_beat >= track.loop_length:
                        quantized_beat -= track.loop_length
                    
                    event = {
                        "beat": quantized_beat,
                        "type": event_type,
                        "data": data
                    }
                    track.events.append(event)

    def _playback_loop(self):
        """High-resolution playback loop running in a thread."""
        while self.playback_active:
            now_beat = self.metronome.get_current_beat_float()
            last_beat = self.last_beat_pos
            self.last_beat_pos = now_beat

            # Check if we moved forward in beat clock
            if now_beat > last_beat:
                # Check for solo override
                any_solo = any(t.is_solo and t.has_data() for t in self.tracks)

                for track in self.tracks:
                    if not track.is_playing or track.is_muted:
                        continue
                    if any_solo and not track.is_solo:
                        continue

                    # Local loop positions
                    l_length = track.loop_length
                    last_loop = last_beat % l_length
                    now_loop = now_beat % l_length

                    # Check for triggers in range
                    events_to_trigger = []
                    if now_loop > last_loop:
                        # Normal interval
                        for ev in track.events:
                            if last_loop <= ev["beat"] < now_loop:
                                events_to_trigger.append(ev)
                    else:
                        # Loop wrapped around
                        for ev in track.events:
                            if last_loop <= ev["beat"] < l_length or 0.0 <= ev["beat"] < now_loop:
                                events_to_trigger.append(ev)

                    # Trigger events
                    if events_to_trigger:
                        self._playing_events = True
                        for ev in events_to_trigger:
                            self._trigger_event(ev, track)
                        self._playing_events = False

            # Polling speed: 2 ms for tight timing
            time.sleep(0.002)

    def _trigger_event(self, ev: dict, track: LooperTrack):
        """Trigger recorded event on the audio engine."""
        ev_type = ev["type"]
        d = ev["data"]

        if ev_type == "drum":
            self.audio_engine.drum_hit(d["pad_idx"], volume=track.volume, pan=track.pan)
        elif ev_type == "note_on":
            self.audio_engine.note_on(d["midi"], d["freq"], velocity=d["velocity"] * track.volume, pan=track.pan)
        elif ev_type == "note_off":
            self.audio_engine.note_off(d["midi"])
        elif ev_type == "chord_on":
            self.audio_engine.chord_on(d["root"], d["quality"], d["octave"], volume=d["volume"] * track.volume, pan=track.pan)
        elif ev_type == "chord_off":
            self.audio_engine.chord_off()
