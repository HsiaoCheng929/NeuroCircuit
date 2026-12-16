#!/usr/bin/env python3
"""Local NeuroCircuit game server for live EEG/EMG and keyboard control."""
import argparse
import threading
import time
from collections import deque
from datetime import datetime
from pathlib import Path
from typing import Literal

import numpy as np
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from eeg_pipeline import FS
from eeg_classifier import predict_window
from game_eeg_gate import EEGGate
from quick_calibration import calibrate, load_base_model

ROOT = Path(__file__).resolve().parent
STATIC = ROOT / 'static'
MAX_SAMPLES_PER_REQUEST = 4096


class Controls(BaseModel):
    relax: float = Field(65, ge=51, le=95)
    focus: float = Field(65, ge=51, le=95)
    relax_s: int = Field(1, ge=1, le=5)
    focus_s: int = Field(1, ge=1, le=5)

    def gate(self):
        return EEGGate(round(1-self.relax/100, 6), self.focus/100,
                       self.relax_s, self.focus_s)


class EEGPayload(BaseModel):
    samples: list[float] = Field(min_length=1, max_length=MAX_SAMPLES_PER_REQUEST)


class EMGPayload(BaseModel):
    value: float


class RecordRequest(BaseModel):
    label: Literal['focus', 'relax']
    seconds: Literal[5, 10] = 10
    trial: int = Field(default=1, ge=1, le=1)


class EmgEdge:
    def __init__(self, high=0.6, low=0.35, cooldown=0.45):
        self.high, self.low, self.cooldown = high, low, cooldown
        self.latched = False
        self.last_fire = -1e6

    def update(self, value, now=None):
        value = float(value)
        now = time.monotonic() if now is None else float(now)
        if not 0 <= value <= 1:
            raise ValueError('EMG envelope must be normalized to [0,1]')
        if value <= self.low:
            self.latched = False
            return False
        if value >= self.high and not self.latched:
            self.latched = True
            if now - self.last_fire >= self.cooldown:
                self.last_fire = now
                return True
        return False


class Session:
    def __init__(self):
        self.lock = threading.RLock()
        self.recording = None
        self.done = {'focus': {}, 'relax': {}}
        self.seconds = None
        self.calibration = None
        self.base = load_base_model()
        self.model_bundle = None
        self.model_path = None
        self.prediction = None
        self.controls = Controls()
        self.gate = self.controls.gate()
        self.emg = EmgEdge()
        self.move_seq = self.rotate_seq = 0
        self.playing = False
        self.buffer = deque(maxlen=FS*4)
        self.since_predict = 0
        self.stream_samples = 0
        self.last_data_at = 0.0
        self.samples_total = 0
        self.logs = []

    def event(self, message):
        self.logs.append({'at': datetime.now().strftime('%H:%M:%S'), 'text': message})
        self.logs = self.logs[-12:]

    def start_record(self, label, seconds=10, trial=1):
        with self.lock:
            if self.recording:
                raise ValueError('A recording is already running')
            if self.playing:
                raise ValueError('Stop the game before recording')
            if self.calibration is not None:
                raise ValueError('Already calibrated; reset to repeat')
            if self.seconds is not None and self.seconds != seconds:
                raise ValueError('Calibration duration must match across both states; reset to change')
            if self.done[label]:
                raise ValueError(f'{label} has already been recorded')
            if label == 'relax' and not self.done['focus']:
                raise ValueError('Record eyes-open Focus before eyes-closed Relax')
            self.seconds = seconds
            self.recording = {'label':label,'kind':'train','trial':1,
                              'required':FS*seconds,'values':[]}
            self.event(f'開始 {seconds} 秒：{label}，{ "睜眼" if label == "focus" else "閉眼"}')

    def ingest_eeg(self, samples):
        values = np.asarray(samples,dtype=float).reshape(-1)
        if values.size == 0 or values.size > MAX_SAMPLES_PER_REQUEST or not np.isfinite(values).all():
            raise ValueError('Expect 1–4096 finite EEG samples per request')
        windows=[]
        with self.lock:
            now=time.monotonic()
            if self.playing and self.last_data_at and now-self.last_data_at > 1.5:
                self.buffer.clear()
                self.since_predict = 0
                self.stream_samples = 0
                self.prediction = None
                self.gate.reset()
                self.event('訊號中斷，重新累積 EEG 視窗以避免舊資料誤觸發')
            self.last_data_at=now
            self.samples_total+=len(values)
            if self.recording is not None:
                r=self.recording
                needed=r['required']-len(r['values'])
                r['values'].extend(values[:needed].tolist())
                if len(r['values'])>=r['required']:
                    self._finish_record()
            if self.playing and self.model_bundle is not None:
                for sample in values:
                    self.buffer.append(float(sample))
                    self.since_predict+=1
                    self.stream_samples+=1
                    if len(self.buffer)>=FS*4 and self.since_predict>=FS:
                        self.since_predict=0
                        windows.append((np.asarray(self.buffer,dtype=float),self.stream_samples/FS))
        for window,at in windows:
            self._predict(window,at)
        return len(values)

    def _finish_record(self):
        r=self.recording
        label=r['label']
        values=np.asarray(r['values'],dtype=float)
        self.done[label][1]=values
        self.recording=None
        self.event(f'{label} 校正錄製完成：{values.size} samples')

    def cancel_record(self):
        with self.lock:
            if not self.recording:
                return False
            self.event('已取消未完成的 EEG 錄製')
            self.recording = None
            if not self.done['focus'] and not self.done['relax']:
                self.seconds = None
            return True

    def train(self):
        with self.lock:
            if self.recording:
                raise ValueError('Wait for calibration recordings to finish')
            if not (self.done['focus'] and self.done['relax']):
                raise ValueError('Need one Focus and one Relax recording')
            if self.calibration is not None:
                raise ValueError('Already calibrated')
            f=self.done['focus'][1].copy()
            r=self.done['relax'][1].copy()
        result=calibrate(self.base,f,r,self.seconds)
        # base model is not retrained on 10 seconds! Only the gate threshold is adapted.
        with self.lock:
            self.calibration=result
            self.model_bundle=self.base
            self.model_path=str(ROOT/'generic_focus_relax_4s.joblib')
            self.gate=self.controls.gate()
            self.event(f'個人門檻建議已計算：{result["quality"]}（無準確率保證）')
        return {'calibrated':True,'calibration':result,'model_retrained':False}

    def _predict(self, window, at_seconds):
        with self.lock:
            bundle=self.model_bundle
            if not bundle or not self.playing:
                return
        try:
            if np.std(window)<1e-6:
                with self.lock:
                    self.prediction=None
                    self.gate.reset()
                return
            classification=predict_window(bundle, window)
            p_focus=classification.focus_probability
        except Exception as exc:
            with self.lock:self.event(f'EEG 推論失敗：{str(exc)[:85]}')
            return
        with self.lock:
            if not self.playing:return
            triggered=self.gate.update(p_focus,at_seconds)
            self.prediction={'p_focus':round(p_focus,4),
                             'p_relax':round(1-p_focus,4),
                             'state':'focus' if p_focus>=.5 else 'relax',
                             'stream_seconds':round(at_seconds,2),
                             'at':time.monotonic()}
            if triggered:
                self.move_seq+=1
                self.event('EEG：持續放鬆達標，播放提示音並前進一格')

    def ingest_emg(self,value):
        with self.lock:
            if self.playing and self.emg.update(value):
                self.rotate_seq+=1
                self.event('EMG：一次肌肉收縮，旋轉一次')
            return self.rotate_seq

    def start_game(self):
        with self.lock:
            self.playing=True
            self.buffer.clear()
            self.since_predict=0
            self.stream_samples=0
            self.gate.reset()
            self.prediction=None
            self.emg=EmgEdge()
            self.event('遊戲開始：閉眼放鬆達標後才能切換；睜眼專注以重新啟用')

    def stop_game(self):
        with self.lock:self.playing=False

    def reset_all(self):
        with self.lock:
            if self.recording:
                raise ValueError('Cannot reset during recording')
            self.playing=False
            self.done={'focus':{},'relax':{}}
            self.seconds=None
            self.calibration=None
            self.model_bundle=None
            self.model_path=None
            self.move_seq=self.rotate_seq=0
            self.buffer.clear()
            self.since_predict=self.stream_samples=0
            self.prediction=None
            self.controls=Controls()
            self.gate=self.controls.gate()
            self.event('已重設短時間校正')

    def configure(self, controls):
        with self.lock:
            # Discard partial timers, but never unlock a previous movement.
            gate = controls.gate()
            gate.armed = self.gate.armed
            self.controls = controls
            self.gate = gate
            self.event(f'EEG 設定更新，放鬆 {controls.relax:g}% / {controls.relax_s} 秒，專注 {controls.focus:g}% / {controls.focus_s} 秒')
            return self.status()

    def status(self):
        with self.lock:
            r=self.recording
            active = None if not r else {
                'label':r['label'],'kind':'train','trial':1,
                'samples':len(r['values']),'required':r['required'],
                'progress':round(len(r['values'])/r['required'],4)}
            now=time.monotonic()
            return {'mode':'live',
                    'sample_rate':FS,'calibration_seconds':self.seconds,
                    'signal_recent':self.last_data_at>0 and now-self.last_data_at<2.5,
                    'playing':self.playing,'recording':active,
                    'training_trials':{label:sorted(v) for label,v in self.done.items()},
                    'model_ready':self.model_bundle is not None,
                    'calibration':self.calibration,
                    'model_path':self.model_path,
                    'prediction':self.prediction if self.prediction and now-self.prediction['at']<8 else None,
                    'controls':self.controls.model_dump(),
                    'confirming':(self.gate.relax_started if self.gate.armed else self.gate.focus_started) is not None,
                    'eeg_armed':self.gate.armed,
                    'eeg_relax_seconds':round(self.gate.relax_elapsed,1),
                    'eeg_focus_seconds':round(self.gate.focus_elapsed,1),
                    'eeg_move_seq':self.move_seq,'emg_rotate_seq':self.rotate_seq,
                    'logs':list(self.logs)}


app=FastAPI(title='NeuroCircuit',version='0.5.1')
SESSION=Session()

@app.get('/')
def index():return FileResponse(STATIC/'index.html')

@app.get('/style.css')
def stylesheet():return FileResponse(STATIC/'style.css',media_type='text/css')

@app.get('/levels.js')
def levels_file():return FileResponse(STATIC/'levels.js',media_type='text/javascript')

@app.get('/app.js')
def javascript():return FileResponse(STATIC/'app.js',media_type='text/javascript')

@app.post('/api/controls')
def controls(request: Controls):
    return SESSION.configure(request)


@app.get('/api/status')
def status():return SESSION.status()

@app.get('/api/classifier/info')
def classifier_info():
    """Public local metadata to help integrate a decoded BrainLink stream."""
    return {'version':'0.5.1', 'model':'Focus / Relax (0=Relax, 1=Focus)',
            'raw_eeg_sampling_hz':FS, 'window_seconds':4,
            'hop_seconds':1, 'feature_count':39,
            'input_endpoint':'POST /api/ingest/eeg',
            'input_example':{'samples':[0.12, 0.13, 0.10]},
            'gate':SESSION.controls.model_dump(),
            'training':'21-subject baseline, 5/10s quick calibration supplies optional threshold',
            'hardware':'Use brainlink_lite_bridge.py for ThinkGear packet decoding over BrainLink Lite Bluetooth COM; physical hardware is required',
            'warning':'Offline classifier scores are not real-time gameplay accuracy'}


@app.post('/api/calibration/record')
def record(request:RecordRequest):
    try:SESSION.start_record(request.label,request.seconds,request.trial)
    except (ValueError,KeyError) as exc:raise HTTPException(400,str(exc))
    return SESSION.status()

@app.post('/api/calibration/cancel')
def cancel():
    try:SESSION.cancel_record()
    except ValueError as exc:raise HTTPException(400,str(exc))
    return SESSION.status()

@app.post('/api/calibration/train')
def train():
    try:return SESSION.train()
    except ValueError as exc:raise HTTPException(400,str(exc))

@app.post('/api/calibration/reset')
def reset_calibration():
    try:SESSION.reset_all()
    except ValueError as exc:raise HTTPException(400,str(exc))
    return SESSION.status()

@app.post('/api/ingest/eeg')
def eeg_ingest(payload:EEGPayload):
    try:n=SESSION.ingest_eeg(payload.samples)
    except ValueError as exc:raise HTTPException(422,str(exc))
    return {'received':n}

@app.post('/api/ingest/emg')
def emg_ingest(payload:EMGPayload):
    try:seq=SESSION.ingest_emg(payload.value)
    except ValueError as exc:raise HTTPException(422,str(exc))
    return {'rotate_seq':seq}

@app.post('/api/game/start')
def game_start():
    SESSION.start_game();return SESSION.status()

@app.post('/api/game/stop')
def game_stop():
    SESSION.stop_game();return SESSION.status()

def cli():
    parser=argparse.ArgumentParser()
    parser.add_argument('--port',type=int,default=8765)
    args=parser.parse_args()
    global SESSION
    SESSION=Session()
    import uvicorn
    print(f'Open http://127.0.0.1:{args.port} in a browser')
    print('LIVE: run brainlink_lite_bridge.py on the paired outgoing COM port; keyboard control is also available')
    uvicorn.run(app,host='127.0.0.1',port=args.port,log_level='warning')


if __name__=='__main__':cli()
