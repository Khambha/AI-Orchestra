# audio/audio_engine.py
# Unified Audio Engine - coordinates procedural synthesis of chords, keyboard, and drums

import numpy as np
import pygame
import threading
import time
from models.config import (
    SAMPLE_RATE, AUDIO_BUFFER, DEFAULT_VOLUME,
    NOTE_DURATION, RELEASE_MS, CHORD_FADE_MS, CHORD_ATTACK_MS
)

# ── Procedural Wave Generators ────────────────────────────────────────────────
def _noise(n: int) -> np.ndarray:
    return np.random.randn(n).astype(np.float32)

def _sine(freq: float, n: int, sample_rate: int) -> np.ndarray:
    t = np.arange(n, dtype=np.float32) / sample_rate
    return np.sin(2 * np.pi * freq * t)

def _exp_decay(n: int, tau: float, sample_rate: int) -> np.ndarray:
    t = np.arange(n, dtype=np.float32) / sample_rate
    return np.exp(-t / tau).astype(np.float32)

def _env(n: int, atk: int, dec: int, sus_lvl: float, rel: int, total: int) -> np.ndarray:
    e = np.ones(total, dtype=np.float32)
    if atk > 0:
        e[:atk] = np.linspace(0, 1, atk)
    d_end = atk + dec
    if dec > 0:
        e[atk:d_end] = np.linspace(1, sus_lvl, dec)
    r_start = total - rel
    if rel > 0:
        e[r_start:] = np.linspace(sus_lvl, 0, rel)
    return e

def _to_pygame_sound(wave: np.ndarray, volume: float) -> pygame.mixer.Sound:
    """Normalize and convert a float32 wave to stereo 16-bit pygame Sound."""
    w = wave * volume
    peak = np.max(np.abs(w))
    if peak > 0:
        w = w / peak
    w = np.clip(w * volume, -1.0, 1.0)
    w16 = (w * 32767).astype(np.int16)
    stereo = np.column_stack([w16, w16])
    return pygame.sndarray.make_sound(np.ascontiguousarray(stereo))

# ── Procedural Drum Voice Synthesizers ────────────────────────────────────────
def _kick_synth(sr) -> np.ndarray:
    n = int(sr * 0.55)
    t = np.arange(n, dtype=np.float32) / sr
    freq_sweep = 160 * np.exp(-t * 28)
    phase = 2 * np.pi * np.cumsum(freq_sweep) / sr
    body = np.sin(phase)
    click = _noise(min(300, n)) * _exp_decay(min(300, n), 0.003, sr)
    body[:len(click)] += click * 0.4
    env = _exp_decay(n, 0.18, sr)
    return body * env

def _snare_synth(sr) -> np.ndarray:
    n = int(sr * 0.28)
    body = _sine(185, n, sr) * 0.6 + _sine(210, n, sr) * 0.4
    snap = _noise(n) * _exp_decay(n, 0.05, sr)
    wave = (body + snap) * _exp_decay(n, 0.10, sr)
    return wave

def _hihat_closed_synth(sr) -> np.ndarray:
    n = int(sr * 0.07)
    wave = _noise(n) * _exp_decay(n, 0.018, sr)
    wave += _sine(9000, n, sr) * _exp_decay(n, 0.008, sr) * 0.3
    return wave

def _hihat_open_synth(sr) -> np.ndarray:
    n = int(sr * 0.40)
    wave = _noise(n) * _exp_decay(n, 0.14, sr)
    wave += _sine(8000, n, sr) * _exp_decay(n, 0.12, sr) * 0.25
    env = _env(n, atk=20, dec=100, sus_lvl=0.7, rel=int(n * 0.3), total=n)
    return wave * env

def _clap_synth(sr) -> np.ndarray:
    n = int(sr * 0.18)
    wave = np.zeros(n, dtype=np.float32)
    for offset_ms in [0, 8, 16]:
        s = int(sr * offset_ms / 1000)
        burst_len = min(int(sr * 0.04), n - s)
        if burst_len > 0:
            wave[s:s+burst_len] += (_noise(burst_len) * _exp_decay(burst_len, 0.015, sr))
    return wave

def _tom_synth(sr, freq=90.0) -> np.ndarray:
    n = int(sr * 0.35)
    t = np.arange(n, dtype=np.float32) / sr
    sweep = freq * np.exp(-t * 12)
    phase = 2 * np.pi * np.cumsum(sweep) / sr
    body = np.sin(phase)
    noise = _noise(n) * _exp_decay(n, 0.025, sr) * 0.15
    wave = (body + noise) * _exp_decay(n, 0.15, sr)
    return wave

def _cowbell_synth(sr) -> np.ndarray:
    n = int(sr * 0.50)
    wave = (_sine(560, n, sr) * 0.6 + _sine(845, n, sr) * 0.4)
    env = _exp_decay(n, 0.12, sr)
    return wave * env

def _crash_synth(sr) -> np.ndarray:
    n = int(sr * 1.20)
    wave = _noise(n) * _exp_decay(n, 0.35, sr)
    wave += _sine(7200, n, sr) * _exp_decay(n, 0.28, sr) * 0.20
    wave += _sine(5400, n, sr) * _exp_decay(n, 0.40, sr) * 0.15
    env = _env(n, atk=30, dec=200, sus_lvl=0.5, rel=int(n * 0.4), total=n)
    return wave * env

# ── Keyboard Instrumental Definitions ──────────────────────────────────────────
KEYBOARD_INSTRUMENTS = {
    "Piano": {
        "partials": [(1.000, 1.0), (2.000, 0.50), (3.000, 0.25), (4.000, 0.12), (5.000, 0.06), (6.000, 0.03)],
        "attack_ms": 10, "decay_curve": 2.8, "noise_lvl": 0.004
    },
    "Keyboard": {
        "partials": [(1.0, 1.0), (2.0, 0.70), (3.0, 0.20), (4.0, 0.10), (0.5, 0.08)],
        "attack_ms": 14, "decay_curve": 1.8, "noise_lvl": 0.002
    },
    "Guitar": {
        "partials": [(1.0, 1.0), (2.0, 0.60), (3.0, 0.40), (4.0, 0.20), (5.0, 0.10), (6.0, 0.05), (7.0, 0.03)],
        "attack_ms": 6, "decay_curve": 4.0, "noise_lvl": 0.008
    },
    "Synth": {
        "partials": [(1.0, 1.0), (2.0, 0.50), (3.0, 0.33), (4.0, 0.25), (5.0, 0.20), (6.0, 0.17), (7.0, 0.14), (8.0, 0.12)],
        "attack_ms": 22, "decay_curve": 0.3, "noise_lvl": 0.001
    },
    "Harmonic": {
        "partials": [(1.000, 1.0), (2.756, 0.40), (5.404, 0.15), (8.933, 0.06), (13.34, 0.02)],
        "attack_ms": 30, "decay_curve": 1.2, "noise_lvl": 0.0
    },
    "Bass": {
        "partials": [(1.0, 1.0), (2.0, 0.80), (3.0, 0.30), (4.0, 0.10)],
        "attack_ms": 8, "decay_curve": 3.5, "noise_lvl": 0.005
    }
}

# ── Keyboard Synth Wave Builder ───────────────────────────────────────────────
def _build_keyboard_note_wave(freq: float, instr: dict, duration: float, sr: int) -> np.ndarray:
    n = int(sr * duration)
    t = np.linspace(0, duration, n, endpoint=False, dtype=np.float32)
    wave = np.zeros(n, dtype=np.float32)

    for ratio, amp in instr["partials"]:
        wave += amp * np.sin(2 * np.pi * freq * ratio * t)

    if instr["noise_lvl"] > 0:
        noise_len = min(int(sr * 0.04), n)
        wave[:noise_len] += instr["noise_lvl"] * np.random.randn(noise_len).astype(np.float32)

    peak = np.max(np.abs(wave))
    if peak > 0:
        wave /= peak

    dc = instr["decay_curve"]
    env = np.exp(-dc * t / duration).astype(np.float32)
    atk = max(1, int(sr * instr["attack_ms"] / 1000))
    env[:atk] *= np.linspace(0, 1, atk, dtype=np.float32)

    return wave * env

# ── Chord Synth Wave Builder ──────────────────────────────────────────────────
def _build_chord_wave(freqs: list, waveform: str, duration: float, sr: int) -> np.ndarray:
    n = int(sr * duration)
    t = np.linspace(0, duration, n, endpoint=False, dtype=np.float32)
    wave = np.zeros(n, dtype=np.float32)

    for freq in freqs:
        if waveform == "organ":
            wave += (0.55 * np.sin(2 * np.pi * freq * t) +
                     0.28 * np.sin(2 * np.pi * 2 * freq * t) +
                     0.12 * np.sin(2 * np.pi * 3 * freq * t) +
                     0.05 * np.sin(2 * np.pi * 4 * freq * t)).astype(np.float32)
        elif waveform == "sine":
            wave += np.sin(2 * np.pi * freq * t).astype(np.float32)
        elif waveform == "triangle":
            wave += (2 / np.pi * np.arcsin(np.sin(2 * np.pi * freq * t))).astype(np.float32)

    peak = np.max(np.abs(wave))
    if peak > 0:
        wave /= peak

    atk = int(sr * CHORD_ATTACK_MS / 1000)
    if 0 < atk < n:
        wave[:atk] *= np.linspace(0, 1, atk)
    return wave

# ── Shared Audio Engines ──────────────────────────────────────────────────────
class AudioEngine:
    def __init__(self):
        # Initialize mixer once
        pygame.mixer.pre_init(frequency=SAMPLE_RATE, size=-16, channels=2, buffer=AUDIO_BUFFER)
        pygame.mixer.init()
        pygame.mixer.set_num_channels(64) # Lots of channels to prevent stealing

        # Pre-render drum sounds (save as sound objects)
        print("[AUDIO] Rendering drum samples...")
        self.drum_sounds = [
            _to_pygame_sound(_kick_synth(SAMPLE_RATE), 0.95),
            _to_pygame_sound(_snare_synth(SAMPLE_RATE), 0.90),
            _to_pygame_sound(_hihat_closed_synth(SAMPLE_RATE), 0.70),
            _to_pygame_sound(_hihat_open_synth(SAMPLE_RATE), 0.65),
            _to_pygame_sound(_clap_synth(SAMPLE_RATE), 0.88),
            _to_pygame_sound(_tom_synth(SAMPLE_RATE), 0.88),
            _to_pygame_sound(_cowbell_synth(SAMPLE_RATE), 0.75),
            _to_pygame_sound(_crash_synth(SAMPLE_RATE), 0.70)
        ]

        # Metronome Click Sounds
        def _metro_click_wave(high: bool) -> np.ndarray:
            n = int(SAMPLE_RATE * 0.04)
            freq = 1800 if high else 900
            return _sine(freq, n, SAMPLE_RATE) * _exp_decay(n, 0.008, SAMPLE_RATE)

        self.click_hi = _to_pygame_sound(_metro_click_wave(True), 0.80)
        self.click_lo = _to_pygame_sound(_metro_click_wave(False), 0.80)

        # Keyboard Synth states
        self.keyboard_synth = KeyboardSynth(self)
        
        # Chord Synth states
        self.chord_synth = ChordSynth(self)

        # Central Mixer Volume settings
        self.master_volume = DEFAULT_VOLUME
        
        # Looper recording events listener
        self.recording_listener = None

    def set_master_volume(self, val: float):
        self.master_volume = val

    def drum_hit(self, pad_idx: int, volume: float = 1.0, pan: float = 0.0):
        """Trigger drum sound with panning and volume."""
        if not pygame.mixer.get_init():
            return
        if 0 <= pad_idx < len(self.drum_sounds):
            ch = pygame.mixer.find_channel(True)
            if ch:
                l_vol, r_vol = self._calc_pan_vol(volume * self.master_volume, pan)
                ch.set_volume(l_vol, r_vol)
                ch.play(self.drum_sounds[pad_idx])
                
                # Notify looper
                if self.recording_listener:
                    self.recording_listener("drum", {"pad_idx": pad_idx})

    def note_on(self, midi: int, freq: float, velocity: float = 0.88, pan: float = 0.0):
        if not pygame.mixer.get_init():
            return
        self.keyboard_synth.note_on(midi, freq, velocity, pan)
        if self.recording_listener:
            self.recording_listener("note_on", {"midi": midi, "freq": freq, "velocity": velocity})

    def note_off(self, midi: int):
        self.keyboard_synth.note_off(midi)
        if self.recording_listener:
            self.recording_listener("note_off", {"midi": midi})

    def all_notes_off(self):
        self.keyboard_synth.all_notes_off()

    def chord_on(self, root: str, quality: str, octave: int, volume: float = 0.82, pan: float = 0.0):
        if not pygame.mixer.get_init():
            return
        self.chord_synth.play_chord(root, quality, octave, volume, pan)
        if self.recording_listener:
            self.recording_listener("chord_on", {"root": root, "quality": quality, "octave": octave, "volume": volume})

    def chord_off(self):
        self.chord_synth.stop_all()
        if self.recording_listener:
            self.recording_listener("chord_off", {})

    def play_metro_click(self, high: bool, volume: float):
        if not pygame.mixer.get_init():
            return
        ch = pygame.mixer.find_channel(True)
        if ch:
            ch.set_volume(volume * self.master_volume)
            ch.play(self.click_hi if high else self.click_lo)

    def _calc_pan_vol(self, vol: float, pan: float) -> tuple[float, float]:
        """Calculates left and right volumes based on pan (-1 to 1) and volume (0 to 1)."""
        if pan <= 0:
            return vol, vol * (1.0 + pan)
        else:
            return vol * (1.0 - pan), vol

    def stop_all_sounds(self):
        """Immediately stops all active sounds and channels without quitting the mixer."""
        if pygame.mixer.get_init():
            pygame.mixer.stop()
        self.keyboard_synth.all_notes_off()
        self.chord_synth.stop_all()

    def cleanup(self):
        self.keyboard_synth.cleanup()
        self.chord_synth.cleanup()
        if pygame.mixer.get_init():
            pygame.mixer.quit()

class KeyboardSynth:
    def __init__(self, parent):
        self.parent = parent
        self._lock = threading.Lock()
        self._channels = {} # midi -> pygame channel
        self._cache = {}    # (midi, instrument) -> Sound
        self.instrument = "Piano"

    def note_on(self, midi: int, freq: float, velocity: float = 0.88, pan: float = 0.0):
        if not pygame.mixer.get_init():
            return
        key = (midi, self.instrument)
        sound = self._get_sound(key, freq)
        with self._lock:
            if midi in self._channels:
                self._channels[midi].stop()
            ch = pygame.mixer.find_channel(True)
            if ch:
                l_vol, r_vol = self.parent._calc_pan_vol(velocity * self.parent.master_volume, pan)
                ch.set_volume(l_vol, r_vol)
                ch.play(sound, loops=0, fade_ms=KEYBOARD_INSTRUMENTS[self.instrument]["attack_ms"])
                self._channels[midi] = ch

    def note_off(self, midi: int):
        with self._lock:
            if midi in self._channels:
                ch = self._channels.pop(midi)
                ch.fadeout(RELEASE_MS)

    def all_notes_off(self):
        with self._lock:
            for ch in self._channels.values():
                ch.fadeout(RELEASE_MS)
            self._channels.clear()

    def set_instrument(self, name: str):
        if name in KEYBOARD_INSTRUMENTS and name != self.instrument:
            self.all_notes_off()
            self.instrument = name

    def active_midis(self) -> set:
        with self._lock:
            return set(self._channels.keys())

    def _get_sound(self, key: tuple, freq: float):
        if key not in self._cache:
            instr = KEYBOARD_INSTRUMENTS[key[1]]
            wave = _build_keyboard_note_wave(freq, instr, NOTE_DURATION, SAMPLE_RATE)
            self._cache[key] = _to_pygame_sound(wave, 1.0)
        return self._cache[key]

    def cleanup(self):
        self.all_notes_off()

class ChordSynth:
    def __init__(self, parent):
        self.parent = parent
        self._lock = threading.Lock()
        self._channels = {} # chord_id -> Channel
        self.waveform = "organ"

    def play_chord(self, root: str, quality: str, octave: int, volume: float = 0.82, pan: float = 0.0):
        if not pygame.mixer.get_init():
            return
        from audio.scales import get_chord_freqs_explicit
        chord_id = f"{root}_{quality}_{octave}"
        freqs = get_chord_freqs_explicit(root, quality, octave)
        
        wave = _build_chord_wave(freqs, self.waveform, 4.0, SAMPLE_RATE)
        sound = _to_pygame_sound(wave, volume)

        with self._lock:
            for ch in self._channels.values():
                ch.fadeout(CHORD_FADE_MS)
            self._channels.clear()
            ch = pygame.mixer.find_channel(True)
            if ch:
                l_vol, r_vol = self.parent._calc_pan_vol(volume * self.parent.master_volume, pan)
                ch.set_volume(l_vol, r_vol)
                ch.play(sound, loops=-1, fade_ms=CHORD_ATTACK_MS)
                self._channels[chord_id] = ch

    def stop_chord(self, chord_id: str):
        with self._lock:
            if chord_id in self._channels:
                self._channels.pop(chord_id).fadeout(CHORD_FADE_MS)

    def stop_all(self):
        with self._lock:
            for ch in self._channels.values():
                ch.fadeout(CHORD_FADE_MS)
            self._channels.clear()

    def cleanup(self):
        self.stop_all()
