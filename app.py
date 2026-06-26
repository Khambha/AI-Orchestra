# app.py
# Main Entry Point for the AI Gesture Music Workstation

import os
import sys

# Ensure this project root is in the import path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from audio.audio_engine import AudioEngine
from audio.metronome import Metronome
from audio.looper import Looper
from ui.main_window import DAWMainWindow

def main():
    print("=================================================================")
    print("      AI GESTURE MUSIC WORKSTATION - BOOTING DIGITAL AUD AUDIO DAW ")
    print("=================================================================")
    
    # 1. Initialize Central Audio Engine
    # Only initializes pygame mixer once for all components
    audio_engine = AudioEngine()

    # 2. Initialize Universal MetronomeTiming Clock
    metronome = Metronome(audio_engine)

    # 3. Initialize Looper Multi-track engine
    looper = Looper(audio_engine, metronome)

    # 4. Launch Tkinter GUI Main Window (DAW Shell)
    # The DAWMainWindow handles starting threads and routing
    app = DAWMainWindow(audio_engine, metronome, looper)
    
    print("[DAW] Boot successful. Launching main GUI loop...")
    app.mainloop()

if __name__ == "__main__":
    main()
