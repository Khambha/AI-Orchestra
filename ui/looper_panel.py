# ui/looper_panel.py
# Looper Panel - displays 10 multi-track loop rows with reactive visual states, click routers, volume, and pan

import tkinter as tk
from tkinter import messagebox
import time
from models.config import (
    THEME_BG, THEME_CARD_BG, THEME_ACCENT, THEME_GREEN, THEME_RED,
    THEME_YELLOW, THEME_BLUE, THEME_TEXT, THEME_TEXT_MUTED, THEME_BORDER
)

class TrackRow(tk.Frame):
    def __init__(self, parent, track, looper, on_select_callback, **kwargs):
        super().__init__(parent, bg=THEME_BG, height=45, **kwargs)
        self.track = track
        self.looper = looper
        self.on_select = on_select_callback
        
        # Click router variables
        self.press_time = 0.0
        self.delete_timer = None
        self.click_timer = None
        
        self._create_widgets()
        self.update_state()

    def _create_widgets(self):
        # ── Track Card/Header ────────────────────────────────────────────────
        self.card = tk.Frame(self, bg="#2B283E", cursor="hand2")
        self.card.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=4, pady=2)

        self.label = tk.Label(self.card, text=f"TRACK {self.track.idx + 1}", font=("Arial", 10, "bold"), fg=THEME_TEXT, bg="#2B283E")
        self.label.pack(side=tk.LEFT, padx=12)

        self.info_lbl = tk.Label(self.card, text="EMPTY", font=("Arial", 8, "bold"), fg=THEME_TEXT_MUTED, bg="#2B283E")
        self.info_lbl.pack(side=tk.RIGHT, padx=12)

        # Bind click, double-click, and long-press to header card and label
        for widget in (self.card, self.label, self.info_lbl):
            widget.bind("<ButtonPress-1>", self._on_press)
            widget.bind("<ButtonRelease-1>", self._on_release)
            widget.bind("<Double-Button-1>", self._on_double)

        # ── Mixer Sliders (Volume, Pan) ───────────────────────────────────────
        slider_frame = tk.Frame(self, bg=THEME_BG)
        slider_frame.pack(side=tk.LEFT, padx=10)

        # Volume slider
        tk.Label(slider_frame, text="VOL", font=("Arial", 7, "bold"), fg=THEME_TEXT_MUTED, bg=THEME_BG).grid(row=0, column=0, padx=2)
        self.vol_slider = tk.Scale(
            slider_frame, from_=0.0, to=1.0, resolution=0.05, orient=tk.HORIZONTAL,
            showvalue=False, bg=THEME_BG, fg=THEME_TEXT, highlightthickness=0,
            troughcolor=THEME_CARD_BG, activebackground=THEME_ACCENT,
            length=80, command=self._on_volume_change
        )
        self.vol_slider.set(self.track.volume)
        self.vol_slider.grid(row=0, column=1, padx=4)

        # Pan slider
        tk.Label(slider_frame, text="PAN", font=("Arial", 7, "bold"), fg=THEME_TEXT_MUTED, bg=THEME_BG).grid(row=0, column=2, padx=2)
        self.pan_slider = tk.Scale(
            slider_frame, from_=-1.0, to=1.0, resolution=0.1, orient=tk.HORIZONTAL,
            showvalue=False, bg=THEME_BG, fg=THEME_TEXT, highlightthickness=0,
            troughcolor=THEME_CARD_BG, activebackground=THEME_ACCENT,
            length=60, command=self._on_pan_change
        )
        self.pan_slider.set(self.track.pan)
        self.pan_slider.grid(row=0, column=3, padx=4)

        # ── Mixer Controls Buttons (Solo, Mute, Record Arm, Delete) ───────────
        ctrl_frame = tk.Frame(self, bg=THEME_BG)
        ctrl_frame.pack(side=tk.RIGHT, padx=6)

        btn_opts = {
            "font": ("Arial", 8, "bold"),
            "bd": 0,
            "height": 1,
            "width": 3,
            "cursor": "hand2"
        }

        # Solo button
        self.solo_btn = tk.Button(ctrl_frame, text="S", bg=THEME_CARD_BG, fg=THEME_TEXT, command=self._toggle_solo, **btn_opts)
        self.solo_btn.pack(side=tk.LEFT, padx=2)

        # Mute button
        self.mute_btn = tk.Button(ctrl_frame, text="M", bg=THEME_CARD_BG, fg=THEME_TEXT, command=self._toggle_mute, **btn_opts)
        self.mute_btn.pack(side=tk.LEFT, padx=2)

        # Record Arm button
        self.arm_btn = tk.Button(ctrl_frame, text="●", bg=THEME_CARD_BG, fg=THEME_RED, command=self._toggle_arm, **btn_opts)
        self.arm_btn.pack(side=tk.LEFT, padx=2)

        # Delete button
        self.del_btn = tk.Button(ctrl_frame, text="❌", bg=THEME_CARD_BG, fg=THEME_TEXT_MUTED, command=self._delete, **btn_opts)
        self.del_btn.pack(side=tk.LEFT, padx=2)

    def _on_volume_change(self, val):
        self.track.volume = float(val)

    def _on_pan_change(self, val):
        self.track.pan = float(val)

    def _toggle_solo(self):
        self.track.is_solo = not self.track.is_solo
        self.update_state()

    def _toggle_mute(self):
        self.track.is_muted = not self.track.is_muted
        self.update_state()

    def _toggle_arm(self):
        self.looper.arm_track(self.track.idx)
        self.on_select(self.track.idx)

    def _delete(self):
        self.track.clear()
        self.update_state()

    # ── Click Router Events ───────────────────────────────────────────────────
    def _on_press(self, event):
        self.press_time = time.time()
        # Start long press timer (1000ms to delete)
        self.delete_timer = self.after(1000, self._handle_long_press)

    def _on_release(self, event):
        # Cancel long press timer
        if self.delete_timer:
            self.after_cancel(self.delete_timer)
            self.delete_timer = None
        
        # Check if click was short
        if time.time() - self.press_time < 0.35:
            # Queue single click (will execute in 220ms unless double click cancels it)
            self.click_timer = self.after(220, self._handle_single_click)

    def _on_double(self, event):
        # Cancel queued single click
        if self.click_timer:
            self.after_cancel(self.click_timer)
            self.click_timer = None
        
        # Execute solo
        self._toggle_solo()

    def _handle_single_click(self):
        # Select and Toggle Mute
        self.on_select(self.track.idx)
        self._toggle_mute()

    def _handle_long_press(self):
        self.delete_timer = None
        self._delete()
        print(f"[LOOPER] Track {self.track.idx + 1} deleted via long-press.")
        # Play a tiny alert or flash
        self.bell()

    # ── Reactive State Styling ────────────────────────────────────────────────
    def update_state(self):
        is_selected = (self.looper.selected_track_idx == self.track.idx)
        
        # Resolve visual indicators based on requirements:
        # Gray: Empty, Red: Recording, Green: Playing, Yellow: Muted, Blue: Selected
        card_bg = "#2B283E" # Empty Gray
        text_fg = THEME_TEXT
        info_text = "EMPTY"

        if self.track.is_recording:
            card_bg = THEME_RED
            text_fg = "#000000"
            info_text = "RECORDING"
        elif self.track.is_armed:
            card_bg = "#4E2034"
            text_fg = THEME_TEXT
            info_text = "ARMED"
        elif self.track.is_playing:
            if self.track.is_muted:
                card_bg = THEME_YELLOW
                text_fg = "#000000"
                info_text = "MUTED"
            else:
                card_bg = THEME_GREEN
                text_fg = "#000000"
                info_text = "PLAYING"
                
                # Deduce loop contents based on events
                types = {ev["type"] for ev in self.track.events}
                if "drum" in types:
                    info_text = "DRUMS"
                elif "note_on" in types:
                    info_text = "KEYS"
                elif "chord_on" in types:
                    info_text = "CHORDS"
        
        # Apply style changes
        self.card.configure(bg=card_bg)
        self.label.configure(bg=card_bg, fg=text_fg)
        self.info_lbl.configure(bg=card_bg, fg=text_fg, text=info_text)

        # Highlight currently selected track row with blue outline/border
        if is_selected:
            self.configure(highlightbackground=THEME_BLUE, highlightthickness=1)
        else:
            self.configure(highlightbackground=THEME_BG, highlightthickness=1)

        # Update button highlights
        self.solo_btn.configure(bg=THEME_BLUE if self.track.is_solo else THEME_CARD_BG,
                                fg=THEME_BG if self.track.is_solo else THEME_TEXT)
        self.mute_btn.configure(bg=THEME_YELLOW if self.track.is_muted else THEME_CARD_BG,
                                fg=THEME_BG if self.track.is_muted else THEME_TEXT)
        self.arm_btn.configure(bg=THEME_RED if self.track.is_recording or self.track.is_armed else THEME_CARD_BG,
                               fg=THEME_BG if self.track.is_recording or self.track.is_armed else THEME_RED)


class LooperPanel(tk.LabelFrame):
    def __init__(self, parent, looper, **kwargs):
        super().__init__(parent, text=" LOOPER WORKSTATION TRACKS (1-10) ", bg=THEME_BG, fg=THEME_ACCENT, font=("Arial", 10, "bold"), **kwargs)
        self.looper = looper
        self.rows = []

        self._create_panel()

    def _create_panel(self):
        # 10 Track Slots
        for i in range(10):
            row = TrackRow(self, self.looper.tracks[i], self.looper, self.on_track_selected)
            row.pack(fill=tk.X, padx=6, pady=2)
            self.rows.append(row)

    def on_track_selected(self, idx):
        self.looper.select_track(idx)
        self.update_states()

    def update_states(self):
        for row in self.rows:
            row.update_state()
