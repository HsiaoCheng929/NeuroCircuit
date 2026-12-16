(() => {
  'use strict';
  const $ = (id) => document.getElementById(id);
  const sections = ['intro', 'levels', 'tutorial', 'mechanics', 'calibrate', 'game'];
  let view = 'intro', lastStatus = null, lastMoveSeq = 0, lastRotateSeq = 0;
  let level = 0, board = [], selection = 0, turns = 0, elapsed = 0, won = false;
  let gameTicker = null, online = false;
  let tutorialPage = 0;
  let pendingLevel = null;
  let tutorialManual=false;
  let chosenDifficulty = 'easy';
  const difficulties = {
    easy: {title:'簡單', desc:'基本接線，熟悉旋轉和選取。'},
    medium: {title:'中等', desc:'單向導線、炸彈與多段路線。'},
    hard: {title:'困難', desc:'多燈取捨，避開炸彈，爭取最高分。'}
  };
  const PROGRESS_KEY = 'neurocircuit_level_progress_v04';
  function getProgress() {try{return JSON.parse(localStorage.getItem(PROGRESS_KEY)||'{}')||{};}catch(e){return {};}}
  function storeProgress(index, bulbs) {
    const existing = getProgress(); const previous = existing[levels[index].id];
    const record = {bulbs,seconds:elapsed,turns,at:new Date().toISOString()};
    if(!previous || bulbs>previous.bulbs ||
        (bulbs===previous.bulbs && (elapsed<previous.seconds ||
         (elapsed===previous.seconds && turns<previous.turns)))){
      existing[levels[index].id]=record;
      try{localStorage.setItem(PROGRESS_KEY,JSON.stringify(existing));}catch(e){/* storage disabled */}
    }
  }

  const TUTORIAL_KEY = 'neurocircuit_tutorial_done_v03';
  let tutorialDoneThisSession = false;
  const tutorialDone = () => {try{return tutorialDoneThisSession || localStorage.getItem(TUTORIAL_KEY)==='yes';}catch(e){return tutorialDoneThisSession;}};
  const rememberTutorial = () => {tutorialDoneThisSession = true;try{localStorage.setItem(TUTORIAL_KEY,'yes');}catch(e){ /* private mode */ }};
  const tutorialPages = [
    {title:'接通電路', text:'旋轉元件，讓電源連到燈泡就過關。', hint:'沒有時間限制', art:'<div class="tutorial-circuit"><b>⚡</b><span>━━━━━━</span><b>💡</b></div>'},
    {title:'選下一格', text:'選取只會由左至右、由上到下，依序走過可旋轉元件。閉眼放鬆並持續達標，提示音響後前進一格。',hint:'鍵盤試玩：→',art:'<div class="tutorial-tiles"><span class="tutorial-selected">1</span><span class="tutorial-arrow">→</span><span>2</span><span>3</span></div>'},
    {title:'旋轉元件', text:'肌肉收縮一次，選到的元件旋轉 90°。',hint:'鍵盤試玩：空白鍵',art:'<div class="tutorial-rotate">└ <span>↻</span> ─</div>'},
    {title:'選錯也能重來', text:'元件只能往下一格選。選錯了就按「本關重來」。困難關卡改為多燈泡計分。', hint:'準備好就開始吧', art:'<div class="tutorial-retry">↺</div>'}
  ];

  // Mechanic introductions appear ONCE, just before the first played level
  // featuring that rule. A player can reopen the guide from any relevant level.
  const MECHANICS_KEY='neurocircuit_mechanics_seen_v05';
  const mechanicInfo={
    diode:{title:'單向導線',symbol:'➜',text:'這條線的方向是固定的，不能旋轉。電流只能沿著箭頭前進，反方向不會導通。'},
    bomb:{title:'炸彈',symbol:'💣',text:'電流只要接到炸彈，所有燈泡都會熄滅，這關算 0 分。可以繼續旋轉元件，避開炸彈後恢復亮燈。'}
  };
  let mechanicQueue=[],mechanicStep=0,mechanicManual=false;
  const mechanicsSeen=()=>{try{return JSON.parse(localStorage.getItem(MECHANICS_KEY)||'{}')||{};}catch(_){return {};}};
  function markMechanicSeen(id){const seen=mechanicsSeen();seen[id]=true;try{localStorage.setItem(MECHANICS_KEY,JSON.stringify(seen));}catch(_){}}
  function renderMechanic(){
    const id=mechanicQueue[mechanicStep],info=mechanicInfo[id];
    $('mechanicSymbol').textContent=info.symbol;
    $('mechanicTitle').textContent=info.title;
    $('mechanicText').textContent=info.text;
    $('mechanicCount').textContent=(mechanicStep+1)+' / '+mechanicQueue.length;
    $('mechanicNext').textContent=mechanicStep+1===mechanicQueue.length?(mechanicManual?'回到遊戲':'開始這關 →'):'知道了，下一個 →';
  }
  function openMechanics(ids,manual=false){
    mechanicQueue=ids;mechanicStep=0;mechanicManual=manual;
    if(ids.length===0){if(manual)setView('game');return;}
    renderMechanic();setView('mechanics');
  }
  async function prepareLevel(index){
    pendingLevel=index;
    if(!tutorialDone()){openTutorial(index);return;}
    await showNewMechanics(index);
  }
  async function showNewMechanics(index){
    pendingLevel=index;
    const seen=mechanicsSeen();
    const needed=(levels[index].features||[]).filter(x=>!seen[x]);
    if(needed.length){openMechanics(needed);return;}
    pendingLevel=null;
    await startGame(index);
  }
  async function nextMechanic(){
    const id=mechanicQueue[mechanicStep];
    if(!mechanicManual)markMechanicSeen(id);
    if(mechanicStep<mechanicQueue.length-1){mechanicStep++;renderMechanic();return;}
    if(mechanicManual){await resumeGame();return;}
    const requested=pendingLevel;pendingLevel=null;
    if(requested!==null)await startGame(requested);
    else openLevels(chosenDifficulty);
  }
  const levels = window.NC_LEVELS || [];
  if(levels.length !== 9) throw new Error('Missing 9 level definitions');
  const order = ['N','E','S','W'];
  const socketBase = {source:['E'], bulb:['W'],straight:['N','S'],elbow:['N','E'],tee:['N','E','W'],diode:['W','E'],bomb:['N','E','S','W']};
  const icons = {source:'⚡',bulb:'💡',bomb:'💣'};
  const editableTypes=new Set(['straight','elbow','tee']);
  const editableTiles=()=>board.filter(x=>editableTypes.has(x.type)).sort((a,b)=>a.r-b.r||a.c-b.c);
  const safe = (v) => String(v).replaceAll('&','&amp;').replaceAll('<','&lt;');

  async function api(path, data) {
    const request = data === undefined ? {} : {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)};
    const response = await fetch('/api/' + path,request);
    const body = await response.json();
    if (!response.ok) throw new Error(typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail));
    return body;
  }
  let toastTimeout;
  function toast(text) {const node=$('toast');node.textContent=text;node.classList.remove('hidden');
    clearTimeout(toastTimeout);toastTimeout=setTimeout(()=>node.classList.add('hidden'),4600);}
  function setView(name) {
    if (!sections.includes(name)) return;
    const wasGame = view==='game';view=name;
    sections.forEach(s=>{$('view-'+s).classList.toggle('hidden',s!==name);});
    if (wasGame && name !== 'game') api('game/stop',{}).catch(()=>{});
    if (name==='calibrate') renderCalibrate();
    window.scrollTo({top:0,behavior:'smooth'});
  }
  function renderTutorial() {
    const page=tutorialPages[tutorialPage];
    $('tutorialTitle').textContent=page.title;
    $('tutorialText').textContent=page.text;
    $('tutorialArt').innerHTML=page.art;
    $('tutorialShortcut').textContent=page.hint;
    $('tutorialCount').textContent=(tutorialPage+1)+' / '+tutorialPages.length;
    $('tutorialPrevious').disabled=tutorialPage===0;
    $('tutorialNext').textContent=tutorialPage===tutorialPages.length-1?'開始遊戲 →':'知道了，下一步 →';
    $('tutorialProgress').replaceChildren();
    for(let i=0;i<tutorialPages.length;i++){
      const bar=document.createElement('span');
      if(i<=tutorialPage)bar.classList.add('on');
      $('tutorialProgress').appendChild(bar);
    }
  }
  function openTutorial(levelIndex=null,manual=false) {
    tutorialManual=manual;
    pendingLevel=manual?null:levelIndex;
    tutorialPage=0;renderTutorial();setView('tutorial');
  }
  async function completeTutorial(){
    rememberTutorial();
    if(tutorialManual){tutorialManual=false;await resumeGame();return;}
    if(pendingLevel!==null){await showNewMechanics(pendingLevel);}
    else openLevels(chosenDifficulty);
  }
  function refreshHome(){
    $('homeVisitNote').textContent=tutorialDone()? '可自由選關，進度保存在這個瀏覽器。' :
       '第一次選關會先看簡短教學；之後可以直接玩。';
    const progress=getProgress();
    for (const option of document.querySelectorAll('[data-difficulty]')){
      const d=option.dataset.difficulty;
      const completed=levels.filter(x=>x.difficulty===d && progress[x.id] && progress[x.id].bulbs>0).length;
      const progressNode=option.querySelector('.difficulty-progress');
      if(progressNode)progressNode.textContent=completed+' / 3';
    }
  }
  function openLevels(difficulty='easy'){
    chosenDifficulty=difficulties[difficulty]?difficulty:'easy';
    $('levelPickerTitle').textContent=difficulties[chosenDifficulty].title;
    $('levelPickerInfo').textContent=difficulties[chosenDifficulty].desc;
    const results=levels.map((spec,index)=>({spec,index})).filter(x=>x.spec.difficulty===chosenDifficulty);
    const progress=getProgress();
    const host=$('levelCards');host.replaceChildren();
    for(const {spec,index} of results){
      const btn=document.createElement('button');btn.className='level-pick';
      const record=progress[spec.id];const total=spec.cells.filter(x=>x[0]==='bulb').length;
      let performance=record ? (spec.goal==='score' ? '最佳 '+record.bulbs+'/'+total+' 顆' : '已過關') : '尚未挑戰';
      btn.innerHTML='<span class="level-pick-number">'+spec.number+'</span>'+
       '<span class="level-pick-state">'+safe(performance)+'</span><span class="pick-chevron">→</span>';
      btn.addEventListener('click',()=>chooseLevel(index));host.appendChild(btn);
    }
    setView('levels');
  }
  function chooseLevel(index){prepareLevel(index);}
  const displayLabel = (key) => key==='focus' ? '睜眼專注 Focus' : '閉眼放鬆 Relax';
  let lastSpokenRelax = false;
  let audioContext = null;
  function wakeAudio() {
    try {
      if(!audioContext){const AC=window.AudioContext||window.webkitAudioContext;
        if(AC) audioContext=new AC();}
      if(audioContext && audioContext.state==='suspended') audioContext.resume();
    } catch(e) { /* Some systems have no audio device */ }
  }
  function playSound(kind='move') {
    try {
      wakeAudio();if(!audioContext)return;
      const notes=kind==='rotate'?[[0,420,.10]]:
        kind==='win'?[[0,587,.10],[.12,740,.11],[.24,880,.24]]:
        kind==='fail'?[[0,320,.15],[.19,230,.24]]:[[0,660,.10],[.14,880,.12]];
      const now=audioContext.currentTime;
      for(const [offset,freq,dur] of notes){
        const osc=audioContext.createOscillator(),vol=audioContext.createGain();
        osc.type='sine';osc.frequency.value=freq;
        vol.gain.setValueAtTime(.001,now+offset);
        vol.gain.linearRampToValueAtTime(kind==='rotate'?.09:.14,now+offset+.015);
        vol.gain.exponentialRampToValueAtTime(.001,now+offset+dur);
        osc.connect(vol);vol.connect(audioContext.destination);
        osc.start(now+offset);osc.stop(now+offset+dur+.02);
      }
    }catch(_){}
  }
  function speakOnly(message){
    if('speechSynthesis' in window){
      try{
        window.speechSynthesis.cancel();
        const utterance=new SpeechSynthesisUtterance(message);
        utterance.lang='zh-TW';utterance.rate=1.06;utterance.volume=1;
        window.speechSynthesis.speak(utterance);
      }catch(_){}
    }
  }
  function announce(message){playSound('move');speakOnly(message);}

  function nextTraining() {
    if(!lastStatus) return {label:'focus',trial:1};
    if(!lastStatus.training_trials.focus.includes(1))return {label:'focus',trial:1};
    if(!lastStatus.training_trials.relax.includes(1))return {label:'relax',trial:1};
    return null;
  }
  function renderCalibrate(){
    const s=lastStatus;if(!s)return;
    const next=nextTraining(),count=s.training_trials.focus.length+s.training_trials.relax.length;
    const duration=$('durationSelect');
    if(s.calibration_seconds)duration.value=String(s.calibration_seconds);
    duration.disabled=count>0||Boolean(s.recording);
    $('recordCounter').textContent=count+'/2';
    $('focusCount').textContent=s.training_trials.focus.length+'/1';
    $('relaxCount').textContent=s.training_trials.relax.length+'/1';
    for(const label of ['focus','relax']){
      const dots=$(label+'Dots');dots.replaceChildren();
      const dot=document.createElement('span');
      if(s.training_trials[label].length)dot.classList.add('complete');
      if(next?.label===label)dot.classList.add('active');
      dots.appendChild(dot);
    }
    const r=s.recording;
    $('recordProgress').style.width=(r?r.progress*100:count===2?100:0)+'%';
    $('recordPercent').textContent=r?Math.round(r.progress*100)+'%':count===2?'100%':'0%';
    const sec=s.calibration_seconds||Number(duration.value);
    $('recordStatus').textContent=r ? '正在記錄 '+r.samples+'/'+r.required+' 筆 EEG' : next ? '已完成 '+count+'/2 段':'兩種狀態皆已錄製';
    $('recordPrompt').textContent=r?displayLabel(r.label):next?displayLabel(next.label):'兩段完成';
    $('recordHint').textContent=r?.label==='focus'?'睜眼看著螢幕，維持專注，直到記錄完成。':
      r?.label==='relax'?'請閉眼保持放鬆，聽到系統宣告完成後再睜眼。':
      next?.label==='focus'?'先睜眼觀察畫面並集中精神 '+sec+' 秒；按下錄製即可開始。':
      next?.label==='relax'?'接著閉眼放鬆 '+sec+' 秒；系統完成會播放語音提示。':
      s.model_ready?'已完成校正，可以進入遊戲。':'請完成校正，計算建議門檻。';
    $('startRecord').classList.toggle('hidden',!next||Boolean(r)||s.model_ready);
    $('startRecord').disabled=Boolean(r);
    $('cancelRecord').classList.toggle('hidden',!r);
    $('trainModel').classList.toggle('hidden',Boolean(next)||s.model_ready||Boolean(r));
    $('goToGame').disabled=!s.model_ready;
    const report=$('calibrationResult');
    if(s.calibration){
      const c=s.calibration;
      report.textContent='校正完成：'+c.quality+'。建議放鬆門檻 '+((1-c.relax_focus_probability_cutoff)*100).toFixed(2)+'%，目前使用 '+s.controls.relax+'%'+
        '。進入關卡後可在「EEG 操作設定」調整。';
    }else report.textContent='使用全班通用模型，根據你的錄製資料提供門檻建議。';
  }
  async function recordNext(){
    const next=nextTraining();if(!next)return;
    wakeAudio();
    try{
      await api('calibration/record',{label:next.label,trial:1,seconds:Number($('durationSelect').value)});
      if(next.label==='relax')announce('請閉上眼睛，開始放鬆。完成後會有聲音通知。');
      else announce('請睜眼集中注意力，開始專注校正。');
      await poll();
    }catch(err){toast('無法錄製：'+err.message);}
  }
  async function train(){
    $('trainModel').disabled=true;
    $('trainModel').textContent='正在計算建議門檻…';
    try {
      const out=await api('calibration/train',{});
      await poll();
      toast('校正完成：'+out.calibration.quality+'。可以進入遊戲。');
    }catch(err){toast('校正失敗：'+err.message);}
    finally{$('trainModel').disabled=false;$('trainModel').textContent='完成校正';}
  }

  function loadLevel(i){
    level=i;won=false;selection=0;turns=0;elapsed=0;
    const spec=levels[level];board=spec.cells.map(([type,r,c,rot])=>({type,r,c,rot}));
    $('levelName').textContent=difficulties[spec.difficulty].title+' '+spec.number;
    $('levelDesc').textContent='選取順序：由左到右、由上到下，只選可旋轉元件。';
    $('levelDifficulty').textContent=difficulties[spec.difficulty].title;
    $('levelNumber').textContent=spec.number+' / 3';
    $('gameMessage').classList.remove('win','danger');
    $('gameMessage').textContent=spec.goal==='score'?
      '盡量點亮更多燈泡，選完最後一格再前進一次可結算。':'接通燈泡、避開炸彈，即可過關。';
    $('finishChallenge').classList.toggle('hidden',spec.goal!=='score');
    $('bulbStat').classList.toggle('hidden',spec.goal!=='score');
    $('specialHelp').classList.toggle('hidden',!(spec.features||[]).length);
    renderBoard();updateGameStats();
  }
  function turnDir(direction,rotations) {return order[(order.indexOf(direction)+rotations)%4];}
  function sockets(tile) {return socketBase[tile.type].map(d=>turnDir(d,tile.rot));}
  function key(tile) {return tile.r+','+tile.c;}
  function connectivity() {
    const map=new Map(board.map(x=>[key(x),x]));const src=board.find(x=>x.type==='source');
    if(!src)return new Set();
    const queue=[src],seen=new Set([key(src)]);
    const delta={N:[-1,0,'S'],E:[0,1,'W'],S:[1,0,'N'],W:[0,-1,'E']};
    for(let i=0;i<queue.length;i++){
      const tile=queue[i];
      // Fixed arrow: electricity can EXIT only in the arrow direction.
      // Bombs/bulbs are endpoints, never conduct onward.
      if(tile.type==='bulb'||tile.type==='bomb')continue;
      const outputs=tile.type==='diode'?[turnDir('E',tile.rot)]:sockets(tile);
      for(const d of outputs){
        const [dr,dc,back]=delta[d];const neighbor=map.get((tile.r+dr)+','+(tile.c+dc));
        if(neighbor && sockets(neighbor).includes(back) &&
           (neighbor.type!=='diode' || back===turnDir('W',neighbor.rot)) &&
           !seen.has(key(neighbor))) {
          seen.add(key(neighbor));queue.push(neighbor);
        }
      }
    }
    return seen;
  }
  function isBombLive(connected){return board.some(t=>t.type==='bomb'&&connected.has(key(t)));}
  function countLit(connected){
    if(isBombLive(connected))return 0;
    return board.filter(t=>t.type==='bulb'&&connected.has(key(t))).length;
  }
  function wiresSvg(tile){
    if(tile.type==='bomb')return '';
    const ends={N:[50,5],E:[95,50],S:[50,95],W:[5,50]};
    return '<svg viewBox="0 0 100 100" aria-hidden="true">'+sockets(tile).map(d=>
      '<line class="wire" x1="50" y1="50" x2="'+ends[d][0]+'" y2="'+ends[d][1]+'"/>').join('')+
      '<circle cx="50" cy="50" r="8" fill="#2b8185" /></svg>';
  }
  function renderBoard(){
    const spec=levels[level];const map=new Map(board.map(tile=>[key(tile),tile]));
    const editable=editableTiles(),selected=editable[selection],connected=connectivity();
    const danger=isBombLive(connected);
    const bulbs=board.filter(x=>x.type==='bulb'),litCount=countLit(connected);
    const positions=new Map(editable.map((tile,i)=>[key(tile),i+1]));
    const boardDom=$('circuitBoard');boardDom.style.gridTemplateColumns='repeat('+spec.cols+', minmax(0,1fr))';
    boardDom.replaceChildren();
    for(let r=0;r<spec.rows;r++)for(let c=0;c<spec.cols;c++){
      const tile=map.get(r+','+c),box=document.createElement('div');
      if(!tile){box.className='tile empty';box.setAttribute('aria-label','空白');}
      else{
        const live=connected.has(key(tile));
        box.className='tile '+(tile.type==='bulb'?'bulb ':tile.type==='source'?'source ':tile.type==='diode'?'diode ':tile.type==='bomb'?'bomb ':'')+
          (selected===tile?'active ':'')+(live?'connected ':'')+
          (tile.type==='bulb'&&live&&!danger?'lit ':'')+
          (tile.type==='bomb'&&live?'bomb-live ':'');
        box.innerHTML=wiresSvg(tile)+
          (Object.hasOwn(icons,tile.type)?'<span class="tile-icon">'+icons[tile.type]+'</span>':'')+
          (tile.type==='diode'?'<span class="tile-arrow" style="transform:rotate('+tile.rot*90+'deg)">➜</span>':'')+
          (positions.has(key(tile))?'<span class="tile-step">'+positions.get(key(tile))+'</span>':'');
        box.title=tile.type==='source'?'電源':tile.type==='bulb'?'燈泡':tile.type==='bomb'?'炸彈：接通會使本關亮燈數歸零':tile.type==='diode'?'單向導線：箭頭方向固定，禁止逆流':'第 '+positions.get(key(tile))+' 個可旋轉元件';
        if(tile.type==='bulb')box.setAttribute('aria-label',!danger&&live?'燈泡已點亮':'燈泡未點亮');
      }
      boardDom.appendChild(box);
    }
    $('selectedBadge').textContent=selected?'目前選取 '+(selection+1)+' / '+editable.length:'已到最後一格';
    $('bulbCount').textContent=litCount+' / '+bulbs.length;
    if(!won){
      const msg=$('gameMessage');
      if(danger){msg.classList.add('danger');msg.textContent='💣 炸彈已接通！全部燈泡熄滅，請調整線路。';}
      else{msg.classList.remove('danger');msg.textContent=spec.goal==='score'?
        '目前點亮 '+litCount+' / '+bulbs.length+' 顆。最後一格再前進一次即可結算。':
        '接通燈泡、避開炸彈，即可過關。';}
      if(spec.goal==='connect'&&litCount===bulbs.length)finishLevel();
    }
  }
  function updateGameStats(){
    $('turnCount').textContent=turns;
    $('timeCount').textContent=String(Math.floor(elapsed/60)).padStart(2,'0')+':'+String(elapsed%60).padStart(2,'0');
  }
  function rotate(via='button'){
    if(view!=='game'||won)return;
    const selected=editableTiles()[selection];
    if(!selected){toast('已到最後一格；請結束挑戰或重新開始。');return;}
    selected.rot=(selected.rot+1)%4;turns++;
    playSound('rotate');renderBoard();updateGameStats();
  }
  // Return movement category, not just boolean, so a closed-eye EEG action can
  // announce completion instead of incorrectly saying it failed to move.
  function move(via='button'){
    if(view!=='game'||won)return 'blocked';
    const editable=editableTiles();
    if(selection>=editable.length-1){
      if(levels[level].goal==='score'){
        finishLevel('advance',via);return 'finished';
      }
      toast('已到最後一格；若尚未接通可重新開始。');return 'blocked';
    }
    selection++;renderBoard();
    playSound('move');return 'moved';
  }
  function finishLevel(method='auto',via='system'){
    if(won)return;
    const spec=levels[level],connected=connectivity(),danger=isBombLive(connected);
    const score=countLit(connected),total=board.filter(x=>x.type==='bulb').length;
    won=true;
    storeProgress(level,score);
    
    playSound(danger?'fail':'win');
    const message=$('gameMessage');message.classList.remove('danger');
    message.classList.add('win');message.replaceChildren();
    const result=document.createElement('div');result.className='result-line';
    if(danger)result.textContent='💣 炸彈已接通，本關 0 分。'+(spec.goal==='score'?'理論最高 '+spec.maxPossible+' 顆。':'');
    else if(spec.goal==='score')result.textContent='💡 點亮 '+score+' / '+total+' 顆，'+
      (score===spec.maxPossible?'達成最佳解！':'理論最高 '+spec.maxPossible+' 顆。');
    else result.textContent='💡 接通成功！';
    message.appendChild(result);
    const summary=document.createElement('small');summary.className='result-summary';
    summary.textContent=turns+' 次旋轉 · '+formatTime(elapsed);
    message.appendChild(summary);
    const actions=document.createElement('div');actions.className='result-actions';message.appendChild(actions);
    const siblings=levels.map((entry,i)=>({entry,i})).filter(x=>x.entry.difficulty===spec.difficulty);
    const next=siblings.find(x=>x.entry.number===spec.number+1);
    if(next){
      const b=document.createElement('button');b.className='primary small';b.textContent='下一關 →';
      b.addEventListener('click',()=>prepareLevel(next.i));actions.appendChild(b);
    }
    const again=document.createElement('button');again.className='secondary small';again.textContent='再玩一次';
    again.addEventListener('click',()=>prepareLevel(level));actions.appendChild(again);
    const chooser=document.createElement('button');chooser.className='secondary small';chooser.textContent='選擇關卡';
    chooser.addEventListener('click',()=>openLevels(spec.difficulty));actions.appendChild(chooser);
    refreshHome();
  }
  function formatTime(n){return String(Math.floor(n/60)).padStart(2,'0')+':'+String(n%60).padStart(2,'0');}
  function finishHard(){
    if(view!=='game'||won||levels[level].goal!=='score')return;
    finishLevel('button','button');
  }
  async function resumeGame(){
    try{
      const result=await api('game/start',{});
      lastMoveSeq=result.eeg_move_seq;lastRotateSeq=result.emg_rotate_seq;
      setView('game');
    }catch(err){toast('無法繼續遊戲：'+err.message);}
  }
  async function startGame(index=0){
    wakeAudio();
    try{
      const result=await api('game/start',{});
      lastMoveSeq=result.eeg_move_seq;lastRotateSeq=result.emg_rotate_seq;
      loadLevel(index);setView('game');
      if(!gameTicker)gameTicker=setInterval(()=>{if(view==='game'&&!won){elapsed++;updateGameStats();}},1000);
      if(!result.model_ready)toast('目前可用鍵盤操作；EEG 控制須先校正。');
    }catch(err){toast('無法進入遊戲：'+err.message);}
  }
  function syncInputs(s){
    if(!s.playing||view!=='game'){
      lastMoveSeq=s.eeg_move_seq;lastRotateSeq=s.emg_rotate_seq;return;
    }
    if(s.eeg_move_seq>lastMoveSeq){
      for(let i=lastMoveSeq;i<s.eeg_move_seq;i++){
        const outcome=move('eeg');
        if(outcome==='moved')speakOnly('已前進一格，請睜眼。');
        else if(outcome==='finished')speakOnly('挑戰已結束，可以睜眼了。');
        else speakOnly('已到最後一格，請重新開始。');
      }
      lastMoveSeq=s.eeg_move_seq;
    }
    if(s.emg_rotate_seq>lastRotateSeq){
      for(let i=lastRotateSeq;i<s.emg_rotate_seq;i++)rotate('emg');
      lastRotateSeq=s.emg_rotate_seq;
    }
  }
  const fields=['relax','focus','relax_s','focus_s'];
  const tuning=$('tuning');
  for(const key of fields.slice(2)){
    for(let n=1;n<=5;n++)$(key).add(new Option(n,n));
  }
  function fillControls(c){
    for(const k of fields)$(k).value=c[k];
  }
  tuning.addEventListener('toggle',()=>{
    if(tuning.open && lastStatus?.controls){
      fillControls(lastStatus.controls);
      $('tuneNote').textContent='門檻可設 51–95%。套用後重新計時，重啟伺服器或重設校正會還原預設值。';
    }
  });
  $('defaults').onclick=()=>{
    fillControls({relax:65,focus:65,relax_s:1,focus_s:1});
    $('tuneNote').textContent='已填入預設值，請按立即套用。';
  };
  $('suggest').onclick=()=>{
    if(!lastStatus?.calibration)return;
    $('relax').value=((1-lastStatus.calibration.relax_focus_probability_cutoff)*100).toFixed(2);
    $('tuneNote').textContent='已填入建議的放鬆門檻，請按立即套用。';
  };
  $('tuneForm').onsubmit=async e=>{
    e.preventDefault();
    const data=Object.fromEntries(fields.map(k=>[k,Number($(k).value)]));
    try{
      const s=await api('controls',data);
      lastStatus=s;renderEEG(s);
      $('tuneNote').textContent='已套用，計時已重設。無須重新校正。';
    }catch(err){$('tuneNote').textContent='設定失敗，請檢查數值與連線。';}
  };
  $('tuneForm').oninput=()=>{$('tuneNote').textContent='變更尚未套用。';};
  function renderEEG(s){
    const p=s.prediction,valid=Boolean(p && s.signal_recent);
    const c=s.controls;
    tuning.hidden=!c || !s.model_ready;
    $('suggest').disabled=!s.calibration;
    if(c)$('probHelp').textContent='放鬆 ≥ '+c.relax+'% 持續 '+c.relax_s+' 秒前進，專注 ≥ '+c.focus+'% 持續 '+c.focus_s+' 秒解鎖。';
    $('probFocus').textContent=valid?Math.round(p.p_focus*100)+'%':'—';
    $('probRelax').textContent=valid?Math.round(p.p_relax*100)+'%':'—';
    $('focusMeter').style.width=(valid?p.p_focus*100:0)+'%';
    $('relaxMeter').style.width=(valid?p.p_relax*100:0)+'%';
    $('eegArmState').textContent=!s.model_ready?'未校正':!valid?'等待 EEG 視窗':
      s.eeg_armed?(s.confirming?'閉眼放鬆確認 '+s.eeg_relax_seconds+'/'+c.relax_s+' 秒':'請閉眼維持放鬆'):
      (s.confirming?'睜眼專注重置 '+s.eeg_focus_seconds+'/'+c.focus_s+' 秒':'已前進，請睜眼專注');
  }
  let isPolling=false;
  async function poll(){
    if(isPolling)return;isPolling=true;
    try{
      const previous=lastStatus;
      const s=await api('status');online=true;lastStatus=s;
      if(view==='calibrate' && previous && !previous.training_trials.relax.includes(1) &&
        s.training_trials.relax.includes(1))announce('閉眼放鬆錄製完成，可以睜眼了。');
      $('modeBadge').className='tag';
      $('modeBadge').textContent=s.mode==='offline'?'離線鍵盤試玩':'本機實體訊號模式';
      $('signalBadge').classList.toggle('online',s.signal_recent);
      $('signalBadge').innerHTML='<i></i>'+(s.mode==='offline'?'未連接生理訊號設備':s.signal_recent?'正在收到 EEG 樣本':'沒有近期 EEG 訊號');
      if(view==='calibrate')renderCalibrate();
      if(view==='game'){renderEEG(s);syncInputs(s);}
    }catch(err){
      if(online){toast('伺服器連線中斷：'+err.message);online=false;}
      $('modeBadge').textContent='伺服器未連線';
    }finally{isPolling=false;}
  }

  $('beginPractice').addEventListener('click',()=>{wakeAudio();setView('calibrate');});
  for(const option of document.querySelectorAll('[data-difficulty]')) {
    option.addEventListener('click',()=>openLevels(option.dataset.difficulty));
  }
  $('openTutorial').addEventListener('click',()=>openTutorial());
  $('tutorialFromGame').addEventListener('click',()=>openTutorial(null,true));
  $('specialHelp').addEventListener('click',()=>openMechanics(levels[level].features||[],true));
  $('mechanicNext').addEventListener('click',nextMechanic);
  $('mechanicBack').addEventListener('click',()=>{if(mechanicManual)resumeGame();else{pendingLevel=null;openLevels(chosenDifficulty);}});
  $('tutorialBackHome').addEventListener('click',()=>{setView('intro');refreshHome();});
  $('backFromLevels').addEventListener('click',()=>{setView('intro');refreshHome();});
  $('backFromCalibration').addEventListener('click',()=>{setView('intro');refreshHome();});
  $('tutorialPrevious').addEventListener('click',()=>{if(tutorialPage>0){tutorialPage--;renderTutorial();}});
  $('tutorialNext').addEventListener('click',()=>{if(tutorialPage<tutorialPages.length-1){tutorialPage++;renderTutorial();}else completeTutorial();});
  $('tutorialSkip').addEventListener('click',completeTutorial);
  $('startRecord').addEventListener('click',recordNext);
  $('trainModel').addEventListener('click',train);
  $('testSound').addEventListener('click',()=>{wakeAudio();announce('校正完成，可以睜眼了。');});
  $('testSoundGame').addEventListener('click',()=>{wakeAudio();announce('已前進一格，請睜眼。');});
  $('cancelRecord').addEventListener('click',async()=>{
    try{await api('calibration/cancel',{});toast('已取消錄製');await poll();}
    catch(err){toast(err.message);}
  });
  $('resetCalibration').addEventListener('click',async()=>{
    if(!confirm('重新校正會清除本次校正狀態，確定嗎？'))return;
    try{await api('calibration/reset',{});await poll();toast('校正狀態已重設');}
    catch(err){toast(err.message);}
  });
  $('goToGame').addEventListener('click',()=>openLevels(chosenDifficulty));
  $('rotateBtn').addEventListener('click',()=>rotate('button'));
  $('moveBtn').addEventListener('click',()=>move('button'));
  $('resetLevel').addEventListener('click',()=>{startGame(level);});
  $('finishChallenge').addEventListener('click',finishHard);
  $('backToIntro').addEventListener('click',()=>{setView('intro');refreshHome();});
  document.addEventListener('keydown',event=>{
    if(tuning.contains(event.target)||view!=='game'||event.ctrlKey||event.altKey||event.metaKey)return;
    if(event.code==='ArrowRight'){event.preventDefault();move('keyboard');}
    if(event.code==='Space'||event.code==='KeyR'){event.preventDefault();rotate('keyboard');}
  });
  loadLevel(0);refreshHome();poll();setInterval(poll,500);
})();
