"""EEG state gate: sustained classified relaxation yields one candidate movement.

The configurable hold time starts after the first qualifying EEG prediction,
not after physical eye closure. Timestamps use stream (sample) time.
A candidate movement is not a verified user intention.
"""
import math


class EEGGate:
    def __init__(self, relax_focus_prob_max=0.30, focus_rearm_prob_min=0.65,
                 relax_hold_seconds=3.0, focus_hold_seconds=2.0,
                 max_gap_seconds=1.25):
        self.relax_focus_prob_max = relax_focus_prob_max
        self.focus_rearm_prob_min = focus_rearm_prob_min
        self.relax_hold_seconds = relax_hold_seconds
        self.focus_hold_seconds = focus_hold_seconds
        self.max_gap_seconds = max_gap_seconds
        self.reset()

    def reset(self):
        self.armed = True
        self.relax_started = None
        self.focus_started = None
        self.last_at = None
        self.relax_elapsed = 0.0
        self.focus_elapsed = 0.0

    def update(self, prob_focus, at_seconds):
        p, t = float(prob_focus), float(at_seconds)
        if not (math.isfinite(p) and 0 <= p <= 1 and math.isfinite(t)):
            raise ValueError('Expect finite probability in [0,1] and stream time')
        if self.last_at is not None and (t <= self.last_at or t-self.last_at > self.max_gap_seconds):
            self.relax_started = self.focus_started = None
            self.relax_elapsed = self.focus_elapsed = 0.0
        self.last_at = t
        if self.armed:
            self.focus_started = None
            if p <= self.relax_focus_prob_max:
                if self.relax_started is None:
                    self.relax_started = t
                self.relax_elapsed = t - self.relax_started
                if self.relax_elapsed >= self.relax_hold_seconds - 1e-8:
                    self.armed = False
                    self.relax_started = None
                    self.relax_elapsed = 0.0
                    self.focus_elapsed = 0.0
                    return True
            else:
                self.relax_started = None
                self.relax_elapsed = 0.0
        else:
            self.relax_started = None
            self.relax_elapsed = 0.0
            if p >= self.focus_rearm_prob_min:
                if self.focus_started is None:
                    self.focus_started = t
                self.focus_elapsed = t - self.focus_started
                if self.focus_elapsed >= self.focus_hold_seconds - 1e-8:
                    self.armed = True
                    self.focus_started = None
                    self.focus_elapsed = 0.0
            else:
                self.focus_started = None
                self.focus_elapsed = 0.0
        return False
