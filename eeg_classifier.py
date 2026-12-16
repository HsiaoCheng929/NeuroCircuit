"""NeuroCircuit EEG binary Focus/Relax classifier, for BrainLink live control.

Input: ONE contiguous 4-second window of already decoded, 512 Hz, raw EEG
(2048 finite samples). Class label 0 = eyes-closed Relax; 1 = eyes-open Focus.
Processing: same clip / 1–40 Hz filter / 39-feature extraction as Exp3.
Model: multi-person offline-trained classifier; short 5/10s calibration adjusts
only an activation threshold in quick_calibration.py, not model weights.

Prediction is not a verified command/intent; EEGGate uses adjustable hold times (default 1 second)
and requires focus before the next move. No hardware is accessed by this module.
"""
from dataclasses import dataclass
import numpy as np
from eeg_pipeline import FS, preprocess
from eeg_features import extract_features

WINDOW_SECONDS = 4
WINDOW_SAMPLES = 4 * FS
HOP_SECONDS = 1


@dataclass(frozen=True)
class EEGPrediction:
    focus_probability: float
    relax_probability: float
    state: str


def predict_window(model_bundle: dict, raw_samples) -> EEGPrediction:
    x = np.asarray(raw_samples, dtype=np.float64).reshape(-1)
    if x.shape != (WINDOW_SAMPLES,):
        raise ValueError(f'Need {WINDOW_SAMPLES} contiguous EEG samples at {FS} Hz')
    if not np.isfinite(x).all():
        raise ValueError('EEG contains NaN/Inf samples')
    if np.std(x) < 1e-6:
        raise ValueError('EEG signal flat / not connected')
    features = extract_features(preprocess(x[None, :]))
    model = model_bundle['model']
    classes = list(model.classes_)
    if set(classes) != {0, 1}:
        raise ValueError(f'Unexpected model class labels {classes}; expect 0=Relax 1=Focus')
    probability = float(model.predict_proba(features)[0][classes.index(1)])
    if not np.isfinite(probability):
        raise ValueError('Classifier probability is not finite')
    probability = max(0.0, min(1.0, probability))
    return EEGPrediction(probability, 1.0-probability,
                         'focus' if probability >= .5 else 'relax')
