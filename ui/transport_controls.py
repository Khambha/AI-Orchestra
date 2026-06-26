# ui/transport_controls.py
# Transport Controls widget - manages play, stop, BPM tempo, quantization, and count-in settings

import tkinter as tk
from tkinter import ttk
import time
from models.config import (
    THEME_BG, THEME_CARD_BG, THEME_ACCENT, THEME_GREEN, THEME_RED,
    THEME_TEXT, THEME_TEXT_MUTED, THEME_BORDER
)

class TransportControls(tk.Frame):
    def __init__(self, parent, looper, metronome, on_state_change=None, **kwargs):
        super().__init__(parent, bg=THEME_CARD_BG, highlightbackground=THEME_BORDER, highlightthickness=1, **kwargs)
        self.looper = looper
        self.metronome = metronome
        self.on_state_change = on_state_change
        
        # Tap tempo tracking variables
        self.tap_times = []

        self._create_widgets()

    def _create_widgets(self):
        # ── Transport Buttons (Play, Stop, Tap) ────────────────────────────────
        btn_frame = tk.Frame(self, bg=THEME_CARD_BG)
        btn_frame.pack(side=tk.LEFT, padx=12, pady=6)

        btn_opts = {
            "font": ("Arial", 10, "bold"),
            "bg": THEME_BG,
            "activebackground": THEME_ACCENT,
            "activeforeground": THEME_BG,
            "bd": 0,
            "padx": 16,
            "pady": 8,
            "cursor": "hand2"
        }

        self.play_btn = tk.Button(btn_frame, text="▶ PLAY", fg=THEME_GREEN, command=self._on_play, **btn_opts)
        self.play_btn.pack(side=tk.LEFT, padx=4)

        self.stop_btn = tk.Button(btn_frame, text="■ STOP", fg=THEME_RED, command=self._on_stop, **btn_opts)
        self.stop_btn.pack(side=tk.LEFT, padx=4)

        self.tap_btn = tk.Button(btn_frame, text="TAP TEMPO", fg=THEME_ACCENT, command=self._on_tap, **btn_opts)
        self.tap_btn.pack(side=tk.LEFT, padx=4)

        # ── BPM Tempo Control ─────────────────────────────────────────────────
        bpm_frame = tk.Frame(self, bg=THEME_CARD_BG)
        bpm_frame.pack(side=tk.LEFT, padx=20)

        bpm_label = tk.Label(bpm_frame, text="TEMPO (BPM)", font=("Arial", 9, "bold"), fg=THEME_TEXT_MUTED, bg=THEME_CARD_BG)
        bpm_label.pack(side=tk.LEFT, padx=4)

        # Custom Styled scale/slider
        self.bpm_var = tk.IntVar(value=self.metronome.get_bpm())
        self.bpm_slider = tk.Scale(
            bpm_frame, from_=40, to_=240, orient=tk.HORIZONTAL,
            variable=self.bpm_var, command=self._on_bpm_slider_change,
            bg=THEME_CARD_BG, fg=THEME_TEXT, highlightthickness=0,
            troughcolor=THEME_BG, activebackground=THEME_ACCENT,
            length=160, showvalue=False
        )
        self.bpm_slider.pack(side=tk.LEFT, padx=6)

        # Text spinbox for micro-adjustments
        self.bpm_spin = tk.Spinbox(
            bpm_frame, from_=40, to_=240, width=5,
            textvariable=self.bpm_var, command=self._on_bpm_spin_change,
            bg=THEME_BG, fg=THEME_TEXT, bd=0, insertbackground=THEME_TEXT,
            buttonbackground=THEME_BG, font=("Arial", 11, "bold"),
            justify=tk.CENTER
        )
        self.bpm_spin.pack(side=tk.LEFT, padx=4)
        self.bpm_spin.bind("<Return>", lambda e: self._on_bpm_spin_change())

        # ── Quantization Setting ──────────────────────────────────────────────
        quant_frame = tk.Frame(self, bg=THEME_CARD_BG)
        quant_frame.pack(side=tk.LEFT, padx=20)

        quant_label = tk.Label(quant_frame, text="QUANTIZATION", font=("Arial", 9, "bold"), fg=THEME_TEXT_MUTED, bg=THEME_CARD_BG)
        quant_label.pack(side=tk.LEFT, padx=4)

        self.quant_var = tk.StringVar(value="None")
        
        # Style Combobox dropdown to fit dark-theme
        combo_style = ttk.Style()
        combo_style.theme_use('clam')
        combo_style.configure("TCombobox", fieldbackground=THEME_BG, background=THEME_CARD_BG,
                              foreground=THEME_TEXT, arrowcolor=THEME_ACCENT, bordercolor=THEME_BORDER)

        self.quant_combo = ttk.Combobox(
            quant_frame, textvariable=self.quant_var, values=["None", "1/4", "1/8", "1/16"],
            state="readonly", width=8, style="TCombobox"
        )
        self.quant_combo.pack(side=tk.LEFT, padx=4)
        self.quant_combo.bind("<<ComboboxSelected>>", self._on_quant_change)

        # ── Count-in Switch ───────────────────────────────────────────────────
        count_frame = tk.Frame(self, bg=THEME_CARD_BG)
        count_frame.pack(side=tk.LEFT, padx=12)

        self.count_var = tk.BooleanVar(value=True)
        self.count_check = tk.Checkbutton(
            count_frame, text="COUNT-IN (4 Beats)", variable=self.count_var,
            command=self._on_count_change, bg=THEME_CARD_BG, fg=THEME_TEXT,
            activebackground=THEME_CARD_BG, activeforeground=THEME_TEXT,
            selectcolor=THEME_BG, font=("Arial", 9, "bold"), cursor="hand2"
        )
        self.count_check.pack(side=tk.LEFT, padx=4)

        # ── Metronome Mute Switch ──────────────────────────────────────────────
        self.mute_var = tk.BooleanVar(value=self.metronome.is_muted())
        self.mute_check = tk.Checkbutton(
            count_frame, text="MUTE METRONOME", variable=self.mute_var,
            command=self._on_mute_change, bg=THEME_CARD_BG, fg=THEME_TEXT,
            activebackground=THEME_CARD_BG, activeforeground=THEME_TEXT,
            selectcolor=THEME_BG, font=("Arial", 9, "bold"), cursor="hand2"
        )
        self.mute_check.pack(side=tk.LEFT, padx=12)

    def _on_play(self):
        self.metronome.start()
        self.looper.start_playback()
        if self.on_state_change:
            self.on_state_change()

    def _on_stop(self):
        self.metronome.stop()
        self.looper.stop_playback()
        # Reset and stop active synth triggers without quitting the mixer
        self.looper.audio_engine.stop_all_sounds()
        if self.on_state_change:
            self.on_state_change()

    def _on_bpm_slider_change(self, val):
        bpm = int(val)
        self.metronome.set_bpm(bpm)
        self.bpm_var.set(bpm)

    def _on_bpm_spin_change(self):
        try:
            bpm = int(self.bpm_var.get())
            self.metronome.set_bpm(bpm)
        except ValueError:
            pass

    def _on_quant_change(self, event):
        self.looper.quantization = self.quant_var.get()
        print(f"[DAW] Quantization set to {self.looper.quantization}")

    def _on_count_change(self):
        self.looper.count_in_enabled = self.count_var.get()
        print(f"[DAW] Count-in enabled: {self.looper.count_in_enabled}")

    def _on_mute_change(self):
        self.metronome.set_mute(self.mute_var.get())
        print(f"[DAW] Metronome mute state set to: {self.metronome.is_muted()}")

    def _on_tap(self):
        """Estimate BPM by tapping beat intervals."""
        now = time.perf_counter()
        self.tap_times.append(now)
        
        # Keep only the last 5 taps
        if len(self.tap_times) > 5:
            self.tap_times.pop(0)

        if len(self.tap_times) >= 2:
            # Calculate average interval in seconds
            intervals = [self.tap_times[i] - self.tap_times[i - 1] for i in range(1, len(self.tap_times))]
            avg_interval = sum(intervals) / len(intervals)
            # Convert interval to BPM
            bpm = int(round(60.0 / avg_interval))
            if 40 <= bpm <= 240:
                self.bpm_var.set(bpm)
                self.metronome.set_bpm(bpm)
                print(f"[DAW] Tap Tempo set BPM to {bpm}")
