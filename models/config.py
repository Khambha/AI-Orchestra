# models/config.py
# Central configuration settings for the AI Gesture Music Workstation

import os

# ── Camera settings ───────────────────────────────────────────────────────────
CAMERA_INDEX = 0
FRAME_WIDTH = 1280
FRAME_HEIGHT = 720
FPS_TARGET = 30

# ── MediaPipe Settings ────────────────────────────────────────────────────────
MP_MAX_HANDS = 2
MP_MIN_DETECTION_CONFIDENCE = 0.75
MP_MIN_TRACKING_CONFIDENCE = 0.75

# ── Pinch Sensitivity Settings (Relative and Absolute) ────────────────────────
# Relative thresholds (divided by wrist-to-middle-MCP distance) for drum/keyboard
PINCH_THRESHOLD_REL          = 0.24
PINCH_RELEASE_HYSTERESIS_REL = 0.28

# Absolute scale distance thresholds (Euclidean) for chord mode
PINCH_THRESHOLD_LEFT = 0.055
PINCH_RELEASE_LEFT = 0.060
PINCH_THRESHOLD_RIGHT = 0.048
PINCH_RELEASE_RIGHT = 0.065

# Keyboard specific pinch thresholds
PINCH_THRESHOLD_KEY = 0.052
PINCH_RELEASE_KEY   = 0.045

RETRIGGER_MS = 80

# Position smoothing (EMA alpha)
EMA_ALPHA = 0.45
TRAIL_MAX_LEN = 10

# ── Audio Parameters ──────────────────────────────────────────────────────────
SAMPLE_RATE = 44100
AUDIO_BUFFER = 256          # 256 samples for ultra-low latency beats
DEFAULT_BPM = 120
MIN_BPM = 40
MAX_BPM = 240
METRO_BEATS = 8             # 8 beats (2 bars of 4/4 or 8/8)
DEFAULT_VOLUME = 0.75
NOTE_DURATION = 3.0         # keyboard note duration in seconds
RELEASE_MS = 220
CHORD_FADE_MS = 200
CHORD_ATTACK_MS = 20

# ── Drum Pad Layout (OpenCV Renderer) ─────────────────────────────────────────
NUM_PADS = 8
PAD_W = 220
PAD_H = 200
PAD_GAP = 18
PAD_MARGIN = 40
PAD_TOP_Y = 130

# ── Keyboard Geometry (OpenCV Renderer) ───────────────────────────────────────
START_OCTAVE = 3
NUM_OCTAVES = 2
WHITE_KEY_W = 64
WHITE_KEY_H = 240
BLACK_KEY_W = 38
BLACK_KEY_H = 152
KEY_GAP = 2
KEYBOARD_Y = 310

# ── Chord Wheels geometry (OpenCV Renderer) ───────────────────────────────────
LEFT_WHEEL_CENTER  = (0.22, 0.52)
RIGHT_WHEEL_CENTER = (0.78, 0.52)
WHEEL_RADIUS_RATIO = 0.23

# ── Colors (BGR for OpenCV Rendering) ─────────────────────────────────────────
COLOR_ACTIVE       = (120, 240, 100) # Crisp Neon Green
COLOR_INACTIVE     = (48, 42, 38)    # Sleek Slate Dark Gray
COLOR_PINCH        = (250, 190, 30)  # Cyber Cyan/Blue
COLOR_HOVER        = (220, 110, 160) # Electric Violet
COLOR_TEXT         = (248, 246, 244) # Warm Off-White
COLOR_DIM_TEXT     = (150, 142, 135) # Muted Silver-Gray
COLOR_BG_BAR       = (24, 18, 14)    # Deep Obsidian Black
COLOR_GLOW         = (60, 255, 200)  # Green glow overlay
COLOR_ACCENT       = (0, 200, 255)   # Cyan
COLOR_TRAIL        = (0, 180, 255)   # Fading orange/yellow trail

# Pad colors palette (one per pad, BGR)
PAD_COLORS = [
    (40, 100, 220),   # Kick - deep blue
    (30, 180, 100),   # Snare - teal
    (20, 220, 220),   # Hihat - cyan
    (100, 60, 200),   # Open HH - purple
    (200, 80, 40),    # Clap - orange
    (40, 140, 255),   # Tom - sky
    (160, 40, 160),   # Cowbell - magenta
    (40, 200, 80),    # Crash - lime
]

# Keyboard colors (BGR)
C_WHITE_KEY     = (245, 242, 235)
C_WHITE_PRESSED = (80, 220, 160)
C_WHITE_HOVER   = (180, 230, 210)
C_BLACK_KEY     = (22, 20, 28)
C_BLACK_PRESSED = (50, 190, 130)
C_BLACK_HOVER   = (60, 80, 70)
C_LABEL_WHITE   = (40, 40, 50)
C_LABEL_BLACK   = (160, 160, 170)

# ── Tkinter Modern Theme Palette (Hex Values) ──────────────────────────────────
THEME_BG = "#0A0910"           # Dark Obsidian Black
THEME_CARD_BG = "#13111E"      # Slate Card Background
THEME_ACCENT = "#00C8FF"       # Cyan Neon
THEME_GREEN = "#78F064"        # Electric Lime Green
THEME_RED = "#FF3C6E"          # Hot Red / Armed
THEME_YELLOW = "#FFD23C"       # Muted / Warn Yellow
THEME_BLUE = "#3C9BFF"         # Selected Blue
THEME_TEXT = "#F8F6F4"         # Off-white Text
THEME_TEXT_MUTED = "#8E8896"   # Muted gray text
THEME_BORDER = "#2B283E"       # Subtle border gray
