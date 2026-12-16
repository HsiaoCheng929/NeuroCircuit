# NeuroCircuit

Biomedical Engineering Lab · Group 4 · Fall 2026

NeuroCircuit is a circuit puzzle game controlled by EEG and EMG. Relaxing with eyes closed advances the selection; focusing with eyes open re-enables the next selection. Forearm muscle contraction rotates the selected wire. There are nine levels across three difficulty settings, including one-way wires, bombs, and multiple-bulb puzzles.

NeuroCircuit 是結合腦波（EEG）與肌電（EMG）的電路解謎遊戲，共三種難度、九個關卡。閉眼放鬆切換元件，睜眼專注解除切換鎖定，握拳旋轉導線。

## 1. Keyboard-only play｜鍵盤試玩

**[Play NeuroCircuit｜立即線上試玩](https://hsiaocheng929.github.io/NeuroCircuit/NeuroCircuit_Keyboard.html)**

No hardware, Python, or installation is required. Open the link above to play directly in your browser. You can also download and extract the repository, then open `NeuroCircuit_Keyboard.html` for offline play.

Select a level, follow the tutorial, and use:

- Right arrow (`→`): select the next wire／切換至下一個元件
- Space or `R`: rotate the selected wire／旋轉元件

不需要安裝任何套件或連接設備，直接點擊上方連結即可線上遊玩。若要離線遊玩，也可以下載並解壓縮本專案，再開啟 `NeuroCircuit_Keyboard.html`。

## 2. Live EEG / EMG control｜實體訊號操作

The project uses a BrainLink Lite and an Arduino Uno connected to the EMG signal-conditioning circuit. The following instructions use the Windows COM ports from the demonstrated setup; change them to match the devices on your computer.

**Hardware safety:** Before attaching electrodes, have the laboratory instructor verify electrical isolation and input protection. The circuit must not be used on a person without suitable isolation. This project is for educational use, not a medical device.

### Installation｜安裝

Use Python 3.11–3.13. Open a terminal in the folder containing `server.py`:

```sh
python -m pip install -r requirements.txt
python check_environment.py
```

If `python` is unavailable on Windows, try `py` instead. The model was serialized with scikit-learn 1.8.0. The environment check uses a synthetic signal only and does not measure classification accuracy.

### Start the game｜啟動遊戲

1. Start the local server in the first terminal:

   ```sh
   python server.py
   ```

   Open <http://127.0.0.1:8765> in a browser. On Windows, `start_live.bat` can also install dependencies and start the server.

2. Pair the BrainLink Lite and start the EEG bridge in a second terminal. Use its outgoing Bluetooth serial port; `COM4` is an example. Close other software using that port.

   ```sh
   python brainlink_lite_bridge.py --list-ports
   python brainlink_lite_bridge.py --port COM4
   ```

   在遊戲首頁選擇「快速校正」，依序完成睜眼專注與閉眼放鬆（預設各 10 秒），計算建議門檻後進入關卡。建議值可在關卡的 EEG 操作設定中自行套用；不會重新訓練模型。

3. Connect the Arduino Uno via USB. The firmware is `G4_Dual/G4_Dual.ino`; upload it only if the correct firmware is not already installed. The demonstrated EMG setup uses **A3, 250 Hz, 115200 baud**. Start the EMG bridge in a third terminal:

   ```sh
   python g4_055.py --port COM5 --game
   ```

   Follow the two rounds of REST/GRIP prompts. Press Enter and hold each state for four seconds. When prompted, enter an active level, relax, and press Enter again. Wait for `READY` before contracting. Press Ctrl+C to stop the bridges and server.

   依序完成兩輪放鬆及握拳校正，最後進入關卡、放鬆並按 Enter；看到 READY 後即可握拳控制旋轉。若出現校正失敗或訊號飽和，請先檢查電路、電極及輸入範圍。

## 3. Source files｜程式架構

| File / directory | Purpose |
|---|---|
| `NeuroCircuit_Keyboard.html` | Standalone keyboard game |
| `static/`, `level_data.json` | Game interface, logic and nine level definitions |
| `server.py` | Local game server and input integration |
| `brainlink_lite_bridge.py` | BrainLink Lite serial acquisition |
| `eeg_features.py`, `eeg_pipeline.py`, `eeg_classifier.py` | EEG feature extraction, preprocessing and classification |
| `quick_calibration.py`, `game_eeg_gate.py` | Personal threshold suggestion and EEG event gating |
| `generic_focus_relax_4s.joblib` | Pretrained EEG model |
| `g4_055.py`, `G4_Dual/` | EMG processing and Arduino firmware |
| `tools/` | Source utilities for rebuilding the offline HTML and generating levels; not needed for normal play |

The historical EEG recordings and original training dataset are not distributed. Calibration samples are held in memory during the session, not written to files. The keyboard version does not simulate physiological signals. The pretrained model is not a clinical or independently validated measure of user intent.

## 4. Rebuilding the keyboard version (optional)

If the game source files in `static/` are changed, regenerate the standalone HTML with:

```sh
python tools/build_offline.py
```

`tools/make_levels.py` regenerates the level definitions and overwrites `level_data.json` and `static/levels.js`; it is not required for playing the game.
