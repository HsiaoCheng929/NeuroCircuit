#!/usr/bin/env python3
"""Check installation and classifier inference without connecting hardware."""
from pathlib import Path
from urllib.request import urlopen
import importlib
import sys

ROOT = Path(__file__).resolve().parent
NEEDED = ('server.py', 'brainlink_lite_bridge.py', 'g4_055.py',
          'eeg_classifier.py', 'eeg_features.py', 'eeg_pipeline.py',
          'game_eeg_gate.py', 'quick_calibration.py', 'generic_focus_relax_4s.joblib',
          'requirements.txt', 'G4_Dual/G4_Dual.ino', 'level_data.json',
          'NeuroCircuit_Keyboard.html', 'static/index.html', 'static/app.js',
          'static/levels.js', 'static/style.css')
print('NeuroCircuit 環境檢查（不連接實體設備）')
print('Python:', sys.version.split()[0])
problems = []
for name in NEEDED:
    if not (ROOT / name).is_file():
        problems.append(f'缺少檔案：{name}')
for module in ('fastapi', 'uvicorn', 'numpy', 'scipy', 'sklearn', 'joblib', 'pydantic', 'serial'):
    try:
        importlib.import_module(module)
        print(f'  {module}: OK')
    except Exception as exc:
        problems.append(f'套件 {module}: {exc}')
try:
    import numpy as np
    import sklearn
    from quick_calibration import load_base_model
    from eeg_classifier import predict_window, WINDOW_SAMPLES
    if sklearn.__version__ != '1.8.0':
        problems.append('scikit-learn 版本需為 1.8.0')
    # Synthetic non-flat waveform verifies the numerical pipeline only.
    x = np.random.default_rng(42).normal(0, 30, WINDOW_SAMPLES)
    result = predict_window(load_base_model(), x)
    assert 0 <= result.focus_probability <= 1
    print('模型與數值推論：OK（合成訊號，不代表辨識準確率）')
except Exception as exc:
    problems.append(f'模型載入／推論失敗：{exc}')
try:
    with urlopen('http://127.0.0.1:8765/api/status', timeout=1):
        print('本機伺服器：可連線')
except Exception:
    print('本機伺服器：尚未啟動（非安裝錯誤）')
if problems:
    print('\n請處理下列問題：')
    for item in problems:
        print(' -', item)
    print('安裝套件：python -m pip install -r requirements.txt')
    sys.exit(1)
print('\n環境檢查通過。實體訊號仍需現場校正。')
