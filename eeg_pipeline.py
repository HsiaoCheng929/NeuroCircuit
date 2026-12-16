"""Shared EEG preprocessing and window feature extraction for live control and calibration."""
import numpy as np
from scipy.signal import butter, sosfiltfilt
from scipy.stats import median_abs_deviation
from eeg_features import FS, extract_features

SOS = butter(4, [1, 40], btype='bandpass', fs=FS, output='sos')

def preprocess(segments):
    """Apply Exp3's robust clipping and zero-phase bandpass row-wise."""
    x = np.asarray(segments, dtype=np.float64).copy()
    median = np.median(x, axis=1, keepdims=True)
    scale = median_abs_deviation(x, axis=1, scale='normal')[:, None]
    scale = np.maximum(scale, 1e-8)
    np.clip(x, median - 4*scale, median + 4*scale, out=x)
    return sosfiltfilt(SOS, x, axis=1)


def record_to_features(data, window_seconds=4, hop_seconds=2):
    """Return features from complete windows without using data after each window."""
    x=np.asarray(data,dtype=float).reshape(-1)
    win,hop=int(window_seconds*FS),int(hop_seconds*FS)
    if x.size<win or not np.all(np.isfinite(x)):
        raise ValueError('Invalid/too short recording: need finite samples for a full window')
    segments=np.stack([x[i:i+win] for i in range(0,len(x)-win+1,hop)])
    return extract_features(preprocess(segments))
