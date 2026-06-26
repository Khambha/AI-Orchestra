# ui/main_window.py
# Main Window - binds timing engines, camera capturing worker, looper rows, transport controllers, and menus

import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from PIL import Image, ImageTk
import time
import os

from models.config import (
    THEME_BG, THEME_CARD_BG, THEME_ACCENT, THEME_GREEN, THEME_RED,
    THEME_TEXT, THEME_TEXT_MUTED, THEME_BORDER, DEFAULT_VOLUME
)
from ui.camera_widget import CameraThread
from ui.transport_controls import TransportControls
from ui.looper_panel import LooperPanel
from gesture.chord_module import ChordGestureModule
from gesture.keyboard_module import KeyboardGestureModule
from gesture.drum_module import DrumGestureModule
from gesture.gesture_control import GestureControlModule
from audio.sample_manager import ProjectManager

class DAWMainWindow(tk.Tk):
    def __init__(self, audio_engine, metronome, looper):
        super().__init__()
        self.audio_engine = audio_engine
        self.metronome = metronome
        self.looper = looper
        
        # Instantiate projects manager
        self.project_manager = ProjectManager(self.looper, self.metronome)

        # DAW settings & states
        self.title("AI Gesture Music Workstation (Professional Integrated DAW)")
        self.geometry("1400x860" if os.name == 'posix' else "1420x860")
        self.configure(bg=THEME_BG)
        
        # Make app DPI aware on Windows for crisp fonts
        try:
            from ctypes import windll
            windll.shcore.SetProcessDpiAwareness(1)
        except:
            pass

        # Setup Gesture modules
        self.chord_module = ChordGestureModule(self.audio_engine)
        self.keyboard_module = KeyboardGestureModule(self.audio_engine)
        self.drum_module = DrumGestureModule(self.audio_engine)
        self.gesture_control = GestureControlModule(self.looper)

        # Active Mode setting
        self.active_mode = "CHORDS" # Default

        # Camera thread image persistence reference
        self.camera_photo = None
        self.fps_rate = 30.0

        # Initialize app_state early so setup functions (like _set_instrument_mode) can access it
        self.app_state = {
            "mode": self.active_mode,
            "metronome": self.metronome,
            "looper": self.looper,
            "chord_module": self.chord_module,
            "keyboard_module": self.keyboard_module,
            "drum_module": self.drum_module,
            "gesture_control": self.gesture_control
        }

        self._build_layouts()
        self._bind_keyboard_shortcuts()
        self._start_timing_and_camera()
        
        # Register state change callback to update looper panel safely on the main thread
        self.looper.on_state_change = lambda: self.after(0, self.looper_panel.update_states)

    def _build_layouts(self):
        # ── 1. Top Title Header ───────────────────────────────────────────────
        header = tk.Frame(self, bg=THEME_BG, height=50)
        header.pack(fill=tk.X, padx=12, pady=6)

        title_lbl = tk.Label(header, text="AI GESTURE WORKSTATION", font=("Arial", 16, "bold"), fg=THEME_ACCENT, bg=THEME_BG)
        title_lbl.pack(side=tk.LEFT)

        sub_lbl = tk.Label(header, text="  |  Professional Loop DAW", font=("Arial", 10), fg=THEME_TEXT_MUTED, bg=THEME_BG)
        sub_lbl.pack(side=tk.LEFT, fill=tk.Y)

        # Project Save / Load / Export Buttons on right
        btn_opts = {
            "font": ("Arial", 9, "bold"),
            "bg": THEME_CARD_BG,
            "fg": THEME_TEXT,
            "activebackground": THEME_ACCENT,
            "activeforeground": THEME_BG,
            "bd": 0,
            "padx": 10,
            "pady": 6,
            "cursor": "hand2"
        }
        
        export_opts = btn_opts.copy()
        export_opts["fg"] = THEME_GREEN
        
        tk.Button(header, text="EXPORT WAV", command=self._export_wav, **export_opts).pack(side=tk.RIGHT, padx=4)
        tk.Button(header, text="LOAD PROJECT", command=self._load_project, **btn_opts).pack(side=tk.RIGHT, padx=4)
        tk.Button(header, text="SAVE PROJECT", command=self._save_project, **btn_opts).pack(side=tk.RIGHT, padx=4)
        tk.Button(header, text="UNDO REC (Z)", command=self._undo_rec, **btn_opts).pack(side=tk.RIGHT, padx=4)

        # ── 2. Middle Content Panes (Camera feed + Looper tracks) ───────────────
        middle_pane = tk.Frame(self, bg=THEME_BG)
        middle_pane.pack(fill=tk.BOTH, expand=True, padx=12, pady=4)

        # Left Column: Camera Feed & Mode Selectors
        left_col = tk.Frame(middle_pane, bg=THEME_BG)
        left_col.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        # Mode Selector row
        mode_frame = tk.Frame(left_col, bg=THEME_BG)
        mode_frame.pack(fill=tk.X, pady=4)

        self.mode_vars = tk.StringVar(value="CHORDS")
        
        mode_btn_opts = {
            "font": ("Arial", 10, "bold"),
            "bg": THEME_CARD_BG,
            "fg": THEME_TEXT_MUTED,
            "activebackground": THEME_ACCENT,
            "activeforeground": THEME_BG,
            "bd": 0,
            "padx": 24,
            "pady": 8,
            "cursor": "hand2"
        }

        self.chord_mode_btn = tk.Button(mode_frame, text="CHORDS MODE (1)", command=lambda: self._set_instrument_mode("CHORDS"), **mode_btn_opts)
        self.chord_mode_btn.pack(side=tk.LEFT, padx=4)

        self.keyboard_mode_btn = tk.Button(mode_frame, text="KEYBOARD MODE (2)", command=lambda: self._set_instrument_mode("KEYBOARD"), **mode_btn_opts)
        self.keyboard_mode_btn.pack(side=tk.LEFT, padx=4)

        self.drum_mode_btn = tk.Button(mode_frame, text="DRUM PAD MODE (3)", command=lambda: self._set_instrument_mode("DRUMS"), **mode_btn_opts)
        self.drum_mode_btn.pack(side=tk.LEFT, padx=4)

        # Camera Display Canvas
        self.camera_canvas = tk.Canvas(left_col, bg="#0E0B16", highlightbackground=THEME_BORDER, highlightthickness=1)
        self.camera_canvas.pack(fill=tk.BOTH, expand=True, pady=4)

        # Right Column: Looper Tracks Station
        right_col = tk.Frame(middle_pane, bg=THEME_BG, width=540)
        right_col.pack(side=tk.RIGHT, fill=tk.BOTH, padx=12)

        self.looper_panel = LooperPanel(right_col, self.looper)
        self.looper_panel.pack(fill=tk.BOTH, expand=True)

        # ── 3. Bottom Transport Bar & Volume Controllers ────────────────────────
        bottom_bar = tk.Frame(self, bg=THEME_BG)
        bottom_bar.pack(fill=tk.X, padx=12, pady=6)

        # Metronome and Play controllers
        self.transport = TransportControls(bottom_bar, self.looper, self.metronome, on_state_change=self.looper_panel.update_states)
        self.transport.pack(side=tk.LEFT, fill=tk.X, expand=True)

        # Master Fader panel
        master_panel = tk.Frame(bottom_bar, bg=THEME_CARD_BG, highlightbackground=THEME_BORDER, highlightthickness=1)
        master_panel.pack(side=tk.RIGHT, padx=12, pady=4)

        tk.Label(master_panel, text="MASTER OUT", font=("Arial", 9, "bold"), fg=THEME_TEXT, bg=THEME_CARD_BG).pack(side=tk.TOP, pady=2)
        
        master_fader_frame = tk.Frame(master_panel, bg=THEME_CARD_BG)
        master_fader_frame.pack(padx=10, pady=4)

        tk.Label(master_fader_frame, text="L", font=("Arial", 7, "bold"), fg=THEME_TEXT_MUTED, bg=THEME_CARD_BG).grid(row=0, column=0)
        self.master_slider = tk.Scale(
            master_fader_frame, from_=0.0, to=1.0, resolution=0.05, orient=tk.HORIZONTAL,
            showvalue=False, bg=THEME_CARD_BG, fg=THEME_TEXT, highlightthickness=0,
            troughcolor=THEME_BG, activebackground=THEME_ACCENT,
            length=120, command=self._on_master_slider_change
        )
        self.master_slider.set(DEFAULT_VOLUME)
        self.master_slider.grid(row=0, column=1, padx=4)
        tk.Label(master_fader_frame, text="R", font=("Arial", 7, "bold"), fg=THEME_TEXT_MUTED, bg=THEME_CARD_BG).grid(row=0, column=2)

        # ── 4. Status Bar (Performance Monitor & Options) ─────────────────────
        status_bar = tk.Frame(self, bg=THEME_BG, height=26)
        status_bar.pack(fill=tk.X, side=tk.BOTTOM, padx=12, pady=2)

        self.perf_lbl = tk.Label(status_bar, text="FPS: 30.0  |  Latency: ~15ms  |  Audio: Pre-loaded", font=("Arial", 8), fg=THEME_TEXT_MUTED, bg=THEME_BG)
        self.perf_lbl.pack(side=tk.LEFT)

        # Gesture control macro checkbox
        self.gesture_check_var = tk.BooleanVar(value=False)
        self.gesture_check = tk.Checkbutton(
            status_bar, text="ENABLE AIR GESTURES CONTROL (Thumbs up / Open palm)",
            variable=self.gesture_check_var, command=self._on_gesture_check_toggle,
            bg=THEME_BG, fg=THEME_ACCENT, activebackground=THEME_BG, activeforeground=THEME_ACCENT,
            selectcolor=THEME_BG, font=("Arial", 8, "bold"), cursor="hand2"
        )
        self.gesture_check.pack(side=tk.RIGHT)

        # Activate selection visual styling on Default Mode
        self._set_instrument_mode("CHORDS")

    def _set_instrument_mode(self, mode: str):
        self.active_mode = mode
        
        # Reset modules to silence triggers
        self.chord_module.reset()
        self.keyboard_module.reset()
        self.drum_module.reset()

        # Update visual states of buttons
        self.chord_mode_btn.configure(bg=THEME_ACCENT if mode == "CHORDS" else THEME_CARD_BG,
                                      fg=THEME_BG if mode == "CHORDS" else THEME_TEXT)
        self.keyboard_mode_btn.configure(bg=THEME_ACCENT if mode == "KEYBOARD" else THEME_CARD_BG,
                                         fg=THEME_BG if mode == "KEYBOARD" else THEME_TEXT)
        self.drum_mode_btn.configure(bg=THEME_ACCENT if mode == "DRUMS" else THEME_CARD_BG,
                                     fg=THEME_BG if mode == "DRUMS" else THEME_TEXT)

        # Synchronize app state
        self.app_state["mode"] = mode
        print(f"[DAW] Active Instrument switched to: {mode}")

    def _on_master_slider_change(self, val):
        self.audio_engine.set_master_volume(float(val))

    def _on_gesture_check_toggle(self):
        self.gesture_control.enabled = self.gesture_check_var.get()
        print(f"[DAW] Air Gestures Control Enabled: {self.gesture_control.enabled}")

    def _update_camera_frame(self, pil_img, avg_fps):
        """Callback from worker thread executing inside the Tkinter GUI thread context."""
        w_canv = self.camera_canvas.winfo_width()
        h_canv = self.camera_canvas.winfo_height()

        # Pass canvas dimensions back to the worker thread for highly optimized OpenCV C++ resizing
        if w_canv > 10 and h_canv > 10:
            self.camera_thread.target_w = w_canv
            self.camera_thread.target_h = h_canv

        self.camera_photo = ImageTk.PhotoImage(pil_img)
        self.camera_canvas.delete("all")
        self.camera_canvas.create_image(0, 0, anchor=tk.NW, image=self.camera_photo)

        # Update performance stats
        self.perf_lbl.configure(text=f"FPS: {avg_fps:.1f}  |  Latency: ~15ms  |  Audio Clock: Pygame Mixer  |  Selected Track: {self.looper.selected_track_idx + 1}")

    def _start_timing_and_camera(self):
        # Start Camera frame thread
        self.camera_thread = CameraThread(self.app_state, lambda img, fps: self.after(0, self._update_camera_frame, img, fps))
        self.camera_thread.start()

    # ── Project File Operations ───────────────────────────────────────────────

    def _save_project(self):
        filepath = filedialog.asksaveasfilename(defaultextension=".json", filetypes=[("JSON Files", "*.json")])
        if filepath:
            success = self.project_manager.save_project(filepath)
            if success:
                messagebox.showinfo("Success", "Project saved successfully!")
            else:
                messagebox.showerror("Error", "Failed to save project file.")

    def _load_project(self):
        filepath = filedialog.askopenfilename(filetypes=[("JSON Files", "*.json")])
        if filepath:
            success = self.project_manager.load_project(filepath)
            if success:
                self.looper_panel.update_states()
                self.bpm_var_sync()
                messagebox.showinfo("Success", "Project loaded successfully!")
            else:
                messagebox.showerror("Error", "Failed to load project file.")

    def _export_wav(self):
        filepath = filedialog.asksaveasfilename(defaultextension=".wav", filetypes=[("WAV Audio Files", "*.wav")])
        if filepath:
            # Show a processing alert
            export_window = tk.Toplevel(self)
            export_window.title("Exporting...")
            export_window.geometry("300x100")
            export_window.configure(bg=THEME_CARD_BG)
            tk.Label(export_window, text="Rendering Loops to Audio...", fg=THEME_TEXT, bg=THEME_CARD_BG, font=("Arial", 10, "bold")).pack(expand=True)
            export_window.update()
            
            success = self.project_manager.export_to_wav(filepath, master_volume=self.master_slider.get())
            export_window.destroy()
            
            if success:
                messagebox.showinfo("Success", f"Project loops exported to WAV successfully!\nFile: {os.path.basename(filepath)}")
            else:
                messagebox.showerror("Error", "Failed to export WAV file.")

    def _undo_rec(self):
        self.looper.undo_record_on_selected_track()
        self.looper_panel.update_states()

    def bpm_var_sync(self):
        bpm = self.metronome.get_bpm()
        self.transport.bpm_var.set(bpm)

    # ── Keyboard Shortcuts Bindings ───────────────────────────────────────────
    def _bind_keyboard_shortcuts(self):
        # Instrument mode selects (1, 2, 3)
        self.bind("1", lambda e: self._set_instrument_mode("CHORDS"))
        self.bind("2", lambda e: self._set_instrument_mode("KEYBOARD"))
        self.bind("3", lambda e: self._set_instrument_mode("DRUMS"))

        # Octave Shift (+ / - / = / _)
        self.bind("+", lambda e: self._shift_octave(1))
        self.bind("=", lambda e: self._shift_octave(1))
        self.bind("-", lambda e: self._shift_octave(-1))
        self.bind("_", lambda e: self._shift_octave(-1))

        # Looper selection keys
        self.bind("a", lambda e: self.looper_panel.rows[self.looper.selected_track_idx]._toggle_arm())
        self.bind("m", lambda e: self.looper_panel.rows[self.looper.selected_track_idx]._toggle_mute())
        self.bind("s", lambda e: self.looper_panel.rows[self.looper.selected_track_idx]._toggle_solo())
        self.bind("d", lambda e: self.looper_panel.rows[self.looper.selected_track_idx]._delete())
        self.bind("z", lambda e: self._undo_rec())
        self.bind("g", lambda e: self._toggle_air_gestures())
        self.bind("c", lambda e: self._toggle_metronome_mute())
        
        # Track select index keys (Q, W, E, R, T, Y, U, I, O, P -> Track 1-10)
        tracks_keys = ['q', 'w', 'e', 'r', 't', 'y', 'u', 'i', 'o', 'p']
        for idx, key in enumerate(tracks_keys):
            self.bind(key, lambda e, i=idx: self.looper_panel.on_track_selected(i))

        # Spacebar toggles Play/Stop
        self.bind("<space>", lambda e: self._toggle_play_stop())

        # Clean exit handler
        self.protocol("WM_DELETE_WINDOW", self._on_window_close)

    def _shift_octave(self, direction):
        if self.active_mode == "CHORDS":
            self.chord_module.octave = max(2, min(6, self.chord_module.octave + direction))
            print(f"[DAW] Chord Octave shifted to: {self.chord_module.octave}")
        elif self.active_mode == "KEYBOARD":
            self.keyboard_module.octave_shift = max(-2, min(2, self.keyboard_module.octave_shift + direction))
            self.keyboard_module.reset()
            print(f"[DAW] Keyboard Octave shift set to: {self.keyboard_module.octave_shift:+d}")

    def _toggle_play_stop(self):
        if self.metronome.active:
            self.transport._on_stop()
        else:
            self.transport._on_play()

    def _toggle_air_gestures(self):
        self.gesture_check_var.set(not self.gesture_check_var.get())
        self._on_gesture_check_toggle()

    def _toggle_metronome_mute(self):
        is_muted = self.metronome.toggle_mute()
        self.transport.mute_var.set(is_muted)
        print(f"[DAW] Metronome Muted: {is_muted}")

    def _on_window_close(self):
        print("[DAW] Shutting down...")
        self.camera_thread.stop()
        self.camera_thread.join(timeout=1.0)
        self.metronome.stop()
        self.looper.stop_playback()
        self.audio_engine.cleanup()
        self.destroy()
