# AI Gesture Music Workstation (Professional Integrated DAW)

Welcome to the **AI Gesture Music Workstation**, a unified gesture-controlled live-looping workstation that merges hand gesture tracking (MediaPipe & OpenCV) with real-time procedural synthesizers. 

Create multi-layered loops, adjust individual volumes and pans, sync loops to a universal metronome clock, switch instruments instantly, and render your songs offline to WAV files.

---

## 🚀 Setup & Execution

The workstation uses your existing Python 3.11 virtual environment which contains all the required libraries pre-configured (`mediapipe`, `opencv-python`, `numpy`, `pygame`, `scipy`, `pillow`).

### Run the Workstation

1. Open your terminal in the workspace root directory:
   `c:\Users\kevin\Desktop\FinalDLProject - Copy`
2. Launch the application using the local Python 3.11 virtual environment:
   ```powershell
   gesture_drumpad\venv\Scripts\python gesture_music_workstation\app.py
   ```

---

## 🎮 DAW Controls & Shortcuts

The application is fully controllable via the mouse, gesture inputs, or keyboard shortcuts.

### Instrument Selection
* **Button "CHORDS" / Press `1`**: Switch to Chord Wheel mode.
  * Left Hand: Pinch to trigger/pulse chord roots.
  * Right Hand: Hover/Pinch to select chord quality (e.g. Major, Minor, Dominant 7th).
  * `+` / `-`: Shift chord octave (2 to 6).
* **Button "KEYBOARD" / Press `2`**: Switch to Piano/Synth Keyboard mode.
  * Pinch over keys to play notes. Supports key locks and debounce boundaries.
  * `+` / `-`: Shift keyboard octave (-2 to 2).
* **Button "DRUMS" / Press `3`**: Switch to Drum Pad mode.
  * Pinch over pads (Kick, Snare, Hi-hat, Open HH, Clap, Tom, Cowbell, Crash) to trigger zero-delay beats.

### Looper Station Shortcuts
* **`Spacebar`**: Start/Stop Playback & Metronome.
* **`Q`, `W`, `E`, `R`, `T`, `Y`, `U`, `I`, `O`, `P`**: Select Tracks 1 through 10.
* **`A`**: Arm recording on selected track.
  * Note: If count-in is enabled, recording starts after a 4-beat visual countdown at the beginning of the next loop cycle.
* **`M`**: Toggle Mute on selected track.
* **`S`**: Toggle Solo on selected track.
* **`D`**: Clear loop on selected track.
* **`Z`**: Undo last recording.

### Air Gestures (Hands-Free Control)
Toggle the check-button at the bottom right to enable macro gesture controls. Hold your hand in the camera frame to execute:
* **Thumbs Up**: Arm recording on the selected track.
* **Open Palm**: Toggle mute on the selected track.
* **Two-Finger Point**: Move selection to the next track.

---

## 🎨 Visual Indicator Guide

The looper rows change color depending on their current status:
* **Gray**: Empty track (No recorded data).
* **Dark Red**: Armed (Record will trigger on beat 0 after count-in).
* **Bright Red**: Recording active (Capturing gesture events).
* **Green**: Playing (Looper playing back events). Shows instrument tag (`DRUMS`, `KEYS`, `CHORDS`).
* **Yellow**: Muted.
* **Blue Outline**: The currently selected track.
