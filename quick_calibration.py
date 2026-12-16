"""One short (5 or 10 second) Focus and Relax sample each.

Use a pretrained, multi-subject classifier; DO NOT fit a new 39-feature
classifier to two recordings. Adjust only the conservative trigger cutoff.
The few overlapping windows are not independent evidence of accuracy.
"""
from pathlib import Path
import numpy as np
import joblib
from eeg_pipeline import record_to_features

MODEL_FILE = Path(__file__).with_name('generic_focus_relax_4s.joblib')


def load_base_model():
    return joblib.load(MODEL_FILE)


def score_windows(bundle, raw):
    x = record_to_features(raw, window_seconds=4, hop_seconds=1)
    probs = bundle['model'].predict_proba(x)
    focus_ix = list(bundle['model'].classes_).index(1)
    return np.asarray(probs[:, focus_ix], dtype=float)


def calibrate(bundle, focus_data, relax_data, seconds):
    if seconds not in (5, 10):
        raise ValueError('Only 5s or 10s quick calibration supported')
    sf = score_windows(bundle, focus_data)
    sr = score_windows(bundle, relax_data)
    mf, mr = float(np.median(sf)), float(np.median(sr))
    separation = mf - mr
    # Only conservative, shrunk threshold calibration; never reverse the labels.
    # 5s gives just two heavily overlapping 4s windows -> smaller adjustment.
    if separation > .10:
        midpoint = (mf + mr)/2
        shrink = 0.15 if seconds == 5 else 0.30
        relax_cutoff = float(np.clip(.30 + shrink*(midpoint - .50), .22, .40))
        quality = '初步可區分' if separation >= .22 else '區分偏弱，建議重新測量'
    else:
        relax_cutoff = .30
        quality = '本次訊號無法可靠區分，建議重新校正'
    # This is NOT model accuracy, held-out accuracy, or an intent detection rate.
    return {'method': '全班通用模型＋短時間個人化觸發門檻',
            'seconds_per_state': seconds,
            'focus_median': round(mf, 4), 'relax_median': round(mr, 4),
            'focus_relax_separation': round(separation, 4),
            'relax_focus_probability_cutoff': round(relax_cutoff, 4),
            'quality': quality,
            'accuracy': None,
            'note': '只有一次短時間閉眼放鬆與睜眼專注，不能估計真正分類準確率；須現場試玩驗證'}
