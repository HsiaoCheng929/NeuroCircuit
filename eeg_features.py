"""The original Experiment 3 EEG feature calculations used by NeuroCircuit."""
import numpy as np
from scipy.signal import welch
from scipy.stats import skew, kurtosis

FS = 512

CORE_BANDS = [('delta', 1, 4), ('theta', 4, 8), ('alpha', 8, 13),
              ('beta', 13, 30), ('gamma', 30, 40)]
SUB_BANDS = [('theta_lo', 4, 6), ('theta_hi', 6, 8),
             ('alpha_lo', 8, 10), ('alpha_hi', 10, 13),
             ('beta_lo', 13, 20), ('beta_hi', 20, 30)]


def bandpowers(freqs, psd, lo, hi):
    """Integrate Welch PSD across [lo, hi), row by row."""
    mask = (freqs >= lo) & (freqs < hi)
    if mask.sum() < 2:
        return np.full(psd.shape[0], 1e-12)
    return np.maximum(np.trapezoid(psd[:, mask], freqs[mask], axis=1), 1e-12)


def extract_features(segments, return_names=False):
    """Extract 39 time- and frequency-domain features from each EEG segment."""
    x = np.asarray(segments, dtype=np.float64)
    if x.ndim != 2 or x.shape[0] == 0:
        raise ValueError('Expected a nonempty 2-D matrix of EEG segments.')
    x = x - x.mean(axis=1, keepdims=True)
    std = np.maximum(x.std(axis=1), 1e-8)
    d = np.diff(x, axis=1)
    dd = np.diff(d, axis=1)
    dstd = np.maximum(d.std(axis=1), 1e-8)
    freq, power = welch(x, fs=FS,
                        nperseg=min(1024, x.shape[1]),
                        noverlap=min(512, x.shape[1] // 2))
    total_power = bandpowers(freq, power, 1, 40)
    names, columns = [], []

    def add(name, values):
        names.append(name)
        columns.append(np.asarray(values, dtype=float))

    add('log_std', np.log1p(std))
    add('log_ptp90', np.log1p(np.percentile(x, 95, axis=1)
                             - np.percentile(x, 5, axis=1)))
    add('log_line_length', np.log1p(np.mean(np.abs(d), axis=1)))
    add('log_rms_diff', np.log1p(dstd))
    add('skewness', skew(x, axis=1))
    add('kurtosis', kurtosis(x, axis=1))
    add('hjorth_mobility', dstd / std)
    add('hjorth_complexity', (np.std(dd, axis=1) / dstd) / (dstd / std))
    add('zero_crossing_rate', np.mean(np.signbit(x[:, 1:]) !=
                                     np.signbit(x[:, :-1]), axis=1))

    powers = {name: bandpowers(freq, power, lo, hi)
              for name, lo, hi in CORE_BANDS + SUB_BANDS}
    for name, _, _ in CORE_BANDS:
        add('log_power_' + name, np.log1p(powers[name]))
        add('rel_power_' + name, powers[name] / total_power)
    for a, b in [('theta', 'beta'), ('alpha', 'beta'), ('alpha', 'theta')]:
        add('log_' + a + '_' + b,
            np.log((powers[a] + 1e-8) / (powers[b] + 1e-8)))

    mask = (freq >= 1) & (freq <= 40)
    spectral_prob = power[:, mask] / (power[:, mask].sum(axis=1, keepdims=True) + 1e-12)
    add('spectral_entropy', -np.sum(spectral_prob * np.log(spectral_prob + 1e-12),
                                    axis=1) / np.log(spectral_prob.shape[1]))
    for name, _, _ in SUB_BANDS:
        add('rel_power_' + name, powers[name] / total_power)
        add('log_power_' + name, np.log1p(powers[name]))
    alpha_mask = (freq >= 8) & (freq <= 13)
    add('alpha_peak_hz', freq[alpha_mask][np.argmax(power[:, alpha_mask], axis=1)])
    add('spectral_centroid', np.sum(power[:, mask] * freq[None, mask], axis=1)
                             / (power[:, mask].sum(axis=1) + 1e-12))
    add('log_total_power', np.log1p(total_power))
    add('relative_theta_alpha', powers['theta'] /
        (powers['theta'] + powers['alpha'] + 1e-12))

    features = np.column_stack(columns)
    if features.shape[1] != 39 or not np.isfinite(features).all():
        raise ValueError(f'Feature extraction returned unexpected shape {features.shape}')
    return (features, names) if return_names else features
