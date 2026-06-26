# audio/mixer.py
# Volume and Panning Mixer Module - coordinates levels and balance for individual looper tracks

class VolumeMixer:
    def __init__(self, looper):
        self.looper = looper

    def set_track_volume(self, track_idx: int, volume: float):
        """Set track volume coefficient (0.0 to 1.0)."""
        if 0 <= track_idx < 10:
            self.looper.tracks[track_idx].volume = max(0.0, min(1.0, volume))

    def set_track_pan(self, track_idx: int, pan: float):
        """Set track pan level (-1.0 for Left, 1.0 for Right)."""
        if 0 <= track_idx < 10:
            self.looper.tracks[track_idx].pan = max(-1.0, min(1.0, pan))

    def toggle_mute(self, track_idx: int):
        if 0 <= track_idx < 10:
            track = self.looper.tracks[track_idx]
            track.is_muted = not track.is_muted
            return track.is_muted
        return False

    def toggle_solo(self, track_idx: int):
        if 0 <= track_idx < 10:
            track = self.looper.tracks[track_idx]
            track.is_solo = not track.is_solo
            return track.is_solo
        return False
