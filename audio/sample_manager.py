# audio/sample_manager.py
# Sample Manager Module - handles JSON project serialization and offline loop rendering to WAV files

import json
import wave
import numpy as np
from audio.audio_engine import (
    SAMPLE_RATE, KEYBOARD_INSTRUMENTS, _build_keyboard_note_wave, _build_chord_wave,
    _kick_synth, _snare_synth, _hihat_closed_synth, _hihat_open_synth,
    _clap_synth, _tom_synth, _cowbell_synth, _crash_synth
)
from audio.scales import get_chord_freqs_explicit

class ProjectManager:
    def __init__(self, looper, metronome):
        self.looper = looper
        self.metronome = metronome

    def save_project(self, filepath: str) -> bool:
        """Serialize looper tracks and metronome settings to a JSON file."""
        try:
            data = {
                "version": "1.0",
                "bpm": self.metronome.get_bpm(),
                "quantization": self.looper.quantization,
                "tracks": []
            }
            
            for track in self.looper.tracks:
                track_data = {
                    "idx": track.idx,
                    "volume": track.volume,
                    "pan": track.pan,
                    "is_muted": track.is_muted,
                    "is_solo": track.is_solo,
                    "loop_length": track.loop_length,
                    "events": track.events # already serializable lists of dicts
                }
                data["tracks"].append(track_data)
                
            with open(filepath, 'w') as f:
                json.dump(data, f, indent=4)
            print(f"[PROJECT] Project saved to {filepath}")
            return True
        except Exception as e:
            print(f"[PROJECT] Save error: {e}")
            return False

    def load_project(self, filepath: str) -> bool:
        """Load looper tracks and metronome settings from a JSON file."""
        try:
            with open(filepath, 'r') as f:
                data = json.load(f)
            
            self.metronome.set_bpm(data.get("bpm", 120))
            self.looper.quantization = data.get("quantization", "None")
            
            # Reset and load tracks
            for t_data in data.get("tracks", []):
                idx = t_data["idx"]
                if 0 <= idx < 10:
                    track = self.looper.tracks[idx]
                    track.clear()
                    track.volume = t_data.get("volume", 1.0)
                    track.pan = t_data.get("pan", 0.0)
                    track.is_muted = t_data.get("is_muted", False)
                    track.is_solo = t_data.get("is_solo", False)
                    track.loop_length = t_data.get("loop_length", 8.0)
                    track.events = t_data.get("events", [])
                    if len(track.events) > 0:
                        track.is_playing = True
            
            print(f"[PROJECT] Project loaded successfully from {filepath}")
            return True
        except Exception as e:
            print(f"[PROJECT] Load error: {e}")
            return False

    def export_to_wav(self, filepath: str, master_volume: float = 0.75) -> bool:
        """
        Offline render the active loop tracks to a standard stereo 16-bit WAV file.
        This provides a zero-latency, studio-quality export.
        """
        try:
            bpm = self.metronome.get_bpm()
            loop_len_beats = 8.0 # default loops are 8 beats
            duration_sec = loop_len_beats * 60.0 / bpm
            total_samples = int(SAMPLE_RATE * duration_sec)
            
            # 2-channel mixed audio buffer
            mixed_output = np.zeros((total_samples, 2), dtype=np.float32)
            
            # Drum synthesis waveform caches
            sr = SAMPLE_RATE
            drum_waves = [
                _kick_synth(sr),
                _snare_synth(sr),
                _hihat_closed_synth(sr),
                _hihat_open_synth(sr),
                _clap_synth(sr),
                _tom_synth(sr),
                _cowbell_synth(sr),
                _crash_synth(sr)
            ]
            
            any_solo = any(t.is_solo and t.has_data() for t in self.looper.tracks)
            
            for track in self.looper.tracks:
                if not track.has_data() or track.is_muted:
                    continue
                if any_solo and not track.is_solo:
                    continue
                    
                # Render track mono buffer
                track_buffer = np.zeros(total_samples, dtype=np.float32)
                
                # We need to pair note_on and note_off to render keyboard envelopes
                events = track.events
                
                # Track keyboard note durations
                active_notes = {} # midi -> (start_beat, freq, velocity)
                
                # Track active chord triggers
                active_chord = None # (start_beat, root, quality, octave, volume)
                
                for ev in events:
                    beat = ev["beat"]
                    ev_type = ev["type"]
                    d = ev["data"]
                    
                    # Ensure beat is within loop range
                    if beat >= loop_len_beats:
                        continue
                        
                    # ── DRUM HITS ───────────────────────────────────────────────────
                    if ev_type == "drum":
                        pad_idx = d["pad_idx"]
                        if 0 <= pad_idx < len(drum_waves):
                            drum_w = drum_waves[pad_idx]
                            start_sample = int(beat * (60.0 / bpm) * sr)
                            length = min(len(drum_w), total_samples - start_sample)
                            if length > 0:
                                track_buffer[start_sample:start_sample+length] += drum_w[:length]
                                
                    # ── KEYBOARD NOTE ON ────────────────────────────────────────────
                    elif ev_type == "note_on":
                        active_notes[d["midi"]] = (beat, d["freq"], d["velocity"])
                        
                    # ── KEYBOARD NOTE OFF ───────────────────────────────────────────
                    elif ev_type == "note_off":
                        midi = d["midi"]
                        if midi in active_notes:
                            start_beat, freq, velocity = active_notes.pop(midi)
                            duration_beats = beat - start_beat
                            if duration_beats <= 0:
                                duration_beats = 0.5 # fallback minimal note length
                                
                            note_dur_sec = duration_beats * 60.0 / bpm
                            instr_params = KEYBOARD_INSTRUMENTS["Piano"] # default export to piano
                            note_w = _build_keyboard_note_wave(freq, instr_params, note_dur_sec, sr) * velocity
                            
                            start_sample = int(start_beat * (60.0 / bpm) * sr)
                            length = min(len(note_w), total_samples - start_sample)
                            if length > 0:
                                track_buffer[start_sample:start_sample+length] += note_w[:length]
                                
                    # ── CHORD ON ────────────────────────────────────────────────────
                    elif ev_type == "chord_on":
                        active_chord = (beat, d["root"], d["quality"], d["octave"], d["volume"])
                        
                    # ── CHORD OFF ───────────────────────────────────────────────────
                    elif ev_type == "chord_off":
                        if active_chord:
                            start_beat, root, quality, octave, volume = active_chord
                            active_chord = None
                            duration_beats = beat - start_beat
                            if duration_beats <= 0:
                                duration_beats = 1.0
                                
                            chord_dur_sec = duration_beats * 60.0 / bpm
                            freqs = get_chord_freqs_explicit(root, quality, octave)
                            chord_w = _build_chord_wave(freqs, "organ", chord_dur_sec, sr) * volume
                            
                            start_sample = int(start_beat * (60.0 / bpm) * sr)
                            length = min(len(chord_w), total_samples - start_sample)
                            if length > 0:
                                track_buffer[start_sample:start_sample+length] += chord_w[:length]
                
                # Clear any lingering active notes at the end of the loop
                for midi, (start_beat, freq, velocity) in active_notes.items():
                    duration_beats = loop_len_beats - start_beat
                    note_dur_sec = duration_beats * 60.0 / bpm
                    note_w = _build_keyboard_note_wave(freq, KEYBOARD_INSTRUMENTS["Piano"], note_dur_sec, sr) * velocity
                    start_sample = int(start_beat * (60.0 / bpm) * sr)
                    length = min(len(note_w), total_samples - start_sample)
                    if length > 0:
                        track_buffer[start_sample:start_sample+length] += note_w[:length]
                        
                # Clear any lingering active chord
                if active_chord:
                    start_beat, root, quality, octave, volume = active_chord
                    duration_beats = loop_len_beats - start_beat
                    chord_dur_sec = duration_beats * 60.0 / bpm
                    freqs = get_chord_freqs_explicit(root, quality, octave)
                    chord_w = _build_chord_wave(freqs, "organ", chord_dur_sec, sr) * volume
                    start_sample = int(start_beat * (60.0 / bpm) * sr)
                    length = min(len(chord_w), total_samples - start_sample)
                    if length > 0:
                        track_buffer[start_sample:start_sample+length] += chord_w[:length]
                
                # Apply track volume and pan into the stereo output
                pan = track.pan
                vol = track.volume
                if pan <= 0:
                    l_gain = vol
                    r_gain = vol * (1.0 + pan)
                else:
                    l_gain = vol * (1.0 - pan)
                    r_gain = vol
                    
                mixed_output[:, 0] += track_buffer * l_gain
                mixed_output[:, 1] += track_buffer * r_gain
                
            # Apply Master Volume Gain
            mixed_output *= master_volume
            
            # Peak normalize
            peak = np.max(np.abs(mixed_output))
            if peak > 1.0:
                mixed_output /= peak
                
            # Clip and convert to 16-bit PCM integer format
            mixed_int16 = (np.clip(mixed_output, -1.0, 1.0) * 32767).astype(np.int16)
            
            # Write to WAV
            with wave.open(filepath, 'wb') as wav_file:
                wav_file.setnchannels(2)
                wav_file.setsampwidth(2) # 16-bit
                wav_file.setframerate(SAMPLE_RATE)
                wav_file.writeframes(mixed_int16.tobytes())
                
            print(f"[PROJECT] Offline rendered export successful: {filepath}")
            return True
        except Exception as e:
            print(f"[PROJECT] Export error: {e}")
            return False
