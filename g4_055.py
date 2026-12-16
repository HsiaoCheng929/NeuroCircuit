"""NeuroCircuit 0.5.5 | Uno USB 250 Hz, A3 firmware. Ctrl+C stops."""
import argparse, time, json, urllib.request, statistics as st
from scipy.signal import iirnotch, lfilter, lfilter_zi
from math import sqrt

def api(path, value=None):
    req=urllib.request.Request('http://127.0.0.1:8765/api/'+path)
    if value is not None:
        req.add_header('Content-Type','application/json')
        req.data=json.dumps(dict(value=value)).encode()
    with urllib.request.urlopen(req,timeout=1) as r:
        return json.load(r)

def send(v):
    return api('ingest/emg',v)['rotate_seq']

class Filter:
    def __init__(self):
        self.b,self.a=iirnotch(60,20,fs=250)
        self.z=None
    def step(self,x):
        if self.z is None:
            self.z=lfilter_zi(self.b,self.a)*x[0]
        y,self.z=lfilter(self.b,self.a,x,zi=self.z)
        return float(y.std())

def read(s):
    x=[]
    end=time.monotonic()+1
    while len(x)<50:
        line=s.readline().strip()
        if line.isdigit() and 0<=int(line)<=1023:
            x.append(int(line))
        if time.monotonic()>end: raise RuntimeError('No stable data. Check USB port and G4_Dual firmware.')
    return x

def setup(s):
    s.reset_input_buffer()
    f=Filter()
    for _ in range(5): f.step(read(s))
    return f

def bar(v):
    return ('#'*round(28*max(0,min(1,v)))).ljust(28)

def sample(s,f):
    x=read(s)
    if s.in_waiting>700: raise RuntimeError('USB backlog. Restart.')
    r=f.step(x)
    ok=min(x)>0 and max(x)<1023
    info='A3 %4d..%4d avg=%5.1f raw=%5.1f RMS=%5.1f'%(min(x),max(x),st.mean(x),st.pstdev(x),r)
    return r,ok,info

def capture(s,label):
    input('\n'+label+' -> Enter, hold 4 seconds')
    f=setup(s)
    a=[]
    for i in range(15):
        r,ok,info=sample(s,f)
        print('%02d/15 %s [%s] %s'%(i+1,info,bar(r/150),'' if ok else 'CLIP'))
        if ok: a.append(r)
    if len(a)<12: raise RuntimeError('Too many clipped blocks. Check input range.')
    return a

def levels(a,b,c,d):
    a,b,c,d=(x[-10:] for x in (a,b,c,d))
    med=list(map(st.median,(a,b,c,d)))
    print("Round 1 REST=%.2f GRIP=%.2f | Round 2 REST=%.2f GRIP=%.2f"%tuple(med))
    lo,hi=med[:2]
    gap=hi-lo
    if abs(gap)<max(2,.2*lo) or (med[3]-med[2])*gap<=0:
        raise RuntimeError("Unstable direction or small gap. No commands sent.")
    for i,block in enumerate((a,b,c,d)):
        scores=[(x-lo)/gap for x in block]
        hits=sum((v>=.60 if i%2 else v<=.35) for v in scores)
        if hits<.8*len(scores):
            raise RuntimeError("Validation failed in block %d. No commands sent."%(i+1))
    print("PASS: grip RMS", "decreases" if gap<0 else "increases")
    return lo,hi

def command(recent,lo,hi,armed):
    scores=[(x-lo)/(hi-lo) for x in recent]
    if max(scores)<=.35:
        return 0,True
    if armed and min(scores[-2:])>=.6:
        return 1,False
    return 0,armed

def run(s,game):
    time.sleep(2)
    s.write(b'E')
    print('Live A3 | raw = AC RMS before notch | RMS = after 60 Hz notch')
    f=setup(s)
    for _ in range(15 if game else 60):
        r,ok,info=sample(s,f)
        print(info,'['+bar(r/150)+']','' if ok else 'CLIP')
    if not game:return
    lo,hi=levels(*(capture(s,label) for label in ('1/4 REST','2/4 GRIP','3/4 REST','4/4 GRIP')))
    if hi<=lo:
        raise RuntimeError('Grip RMS lower than rest. Check signal before playing.')
    print('Trigger RMS %.2f, release RMS %.2f'%(lo+.6*(hi-lo),lo+.35*(hi-lo)))
    input('Relax, open a game level, then Enter')
    if not api('status')['playing']: raise RuntimeError('Enter an active game level first.')
    f=setup(s)
    seq=send(0)
    recent=[]
    armed=False
    clips=0
    print('Wait for READY before gripping. Ctrl+C stops.')
    while True:
        r,ok,info=sample(s,f)
        if not ok:
            clips+=1
            recent.clear()
            armed=False
            print(info,'CLIP - release')
            if clips>=3: raise RuntimeError('Repeated clipping. Check input range.')
            continue
        clips=0
        recent=(recent+[r])[-3:]
        if len(recent)<3: continue
        v=max(0,min(1,(st.median(recent)-lo)/(hi-lo)))
        pulse,armed=command(recent,lo,hi,armed)
        old=seq
        seq=send(pulse)
        label=('ROTATED' if seq>old else 'NO EVENT') if pulse else ('READY' if armed else 'RELEASE')
        print(info,'['+bar(v)+']',label,'rotate=',seq)

if __name__=='__main__':
    import serial
    p=argparse.ArgumentParser()
    p.add_argument('--port',default='COM5')
    p.add_argument('--game',action='store_true')
    opt=p.parse_args()
    try:
        with serial.Serial(opt.port,115200,timeout=.25,write_timeout=1) as s:
            try:run(s,opt.game)
            finally:s.write(b'S');s.flush()
    except KeyboardInterrupt:pass
    except Exception as e:raise SystemExit(str(e))
