"""Build standalone v0.5.1 keyboard-only HTML from the same application UI."""
from pathlib import Path

root=Path(__file__).resolve().parent.parent
page=(root/'static/index.html').read_text(encoding='utf-8')
css=(root/'static/style.css').read_text(encoding='utf-8')
script=(root/'static/app.js').read_text(encoding='utf-8')
level_script=(root/'static/levels.js').read_text(encoding='utf-8')
page=page.replace('<link rel="stylesheet" href="/style.css" />', '<style>\n'+css+'\n</style>')
page=page.replace('<script src="/levels.js"></script>', '')
page=page.replace('<script src="/app.js"></script>', '')
page=page.replace('id="beginPractice">快速校正</button>', 'id="beginPractice" disabled title="離線版不支援 EEG 校正">快速校正（需伺服器）</button>')
page=page.replace('<title>NeuroCircuit｜電路解謎</title>', '<title>NeuroCircuit｜離線鍵盤試玩</title>')
page=page.replace('支援 EEG／EMG 與鍵盤操作', '離線鍵盤版 · 不需要 EEG／EMG 設備')
# Replace network API with a deterministic offline stub. No sensor signals are simulated.
stub='''
  <script>
    (() => {
      const status = {
        mode:'offline', signal_recent:false, training_trials:{focus:[],relax:[]},
        model_ready:false, recording:null, calibration:null,
        eeg_move_seq:0, emg_rotate_seq:0,
        playing:false, prediction:null
      };
      window.fetch = async (path) => {
        if (typeof path !== 'string' || !path.startsWith('/api/')) {
          return {ok:false, json:async()=>({detail:'離線版沒有網路資源'})};
        }
        if (path.endsWith('/game/start')) status.playing = true;
        if (path.endsWith('/game/stop')) status.playing = false;
        return {ok:true, json:async()=>({...status})};
      };
    })();
  </script>
'''
page=page.replace('</body>',stub+'\n<script>\n'+level_script+'\n</script>\n<script>\n'+script+'\n</script>\n</body>')
out=root/'NeuroCircuit_Keyboard.html'
out.write_text(page,encoding='utf-8')
print(out)
