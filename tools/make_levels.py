"""Generate 9 compact directional/avoid-the-bomb NeuroCircuit puzzles.

Cells: [type,row,column,clockwise_quarter_turns]. 'diode' is FIXED;
its arrow points from the rotated W input to the rotated E output.
'bomb' is an all-side danger endpoint; if any live wire reaches it,
all bulbs are considered off, but the player may rotate away before finishing.
"""
from pathlib import Path
import json,itertools,random,collections
ROOT=Path(__file__).resolve().parent.parent
S=lambda kind,r,c,k=0:[kind,r,c,k]
# Clear, fixed starting structures. Rotatable pieces are always scanned
# from left to right, top to bottom; special fixed objects are skipped.
entries=[
 ('easy',1,3,5,[S('source',1,0),S('straight',1,1),S('straight',1,2),S('straight',1,3),S('bulb',1,4)]),
 ('easy',2,4,5,[S('source',1,0),S('straight',1,1),S('elbow',1,2),S('straight',2,2),S('elbow',3,2),S('straight',3,3),S('bulb',3,4)]),
 ('easy',3,4,5,[S('source',0,0),S('elbow',0,1),S('straight',1,1),S('elbow',2,1),S('straight',2,2),S('elbow',2,3),S('elbow',3,3),S('bulb',3,4)]),
 # First appears: one-way fixed arrow pointing east.
 ('medium',1,3,5,[S('source',2,0),S('elbow',2,1),S('straight',1,1),S('elbow',0,1),S('diode',0,2,0),S('straight',0,3),S('bulb',0,4)]),
 # First appears: bomb. A T-junction can avoid feeding the dangerous north branch.
 ('medium',2,3,5,[S('source',1,0),S('tee',1,1),S('bomb',0,1),S('elbow',1,2),S('elbow',2,2),S('straight',2,3),S('elbow',2,4),S('bulb',1,4,3)]),
 # Both types together; takes several turns, up to 4x5.
 ('medium',3,4,5,[S('source',3,0),S('elbow',3,1),S('straight',2,1),S('tee',1,1),S('bomb',0,1),S('diode',1,2),S('elbow',1,3),S('diode',2,3,1),S('elbow',3,3),S('bulb',3,4)]),
 # Multi-bulb: first T-junction must steer clear of north bomb;
 # second T-junction chooses two of three bulbs; fixed diode leads right.
 ('hard',1,4,5,[S('source',1,0),S('tee',1,1),S('bomb',0,1),S('tee',1,2),S('bulb',0,2,3),S('diode',1,3),S('bulb',1,4),S('straight',2,2),S('bulb',3,2,1)]),
 # Two T junctions trade off 4 bulbs and avoid south bomb.
 ('hard',2,3,5,[S('source',1,0),S('straight',1,1),S('tee',1,2),S('tee',1,3),S('bulb',1,4),S('bulb',0,2,3),S('bulb',2,2,1),S('bulb',0,3,3),S('bomb',2,3)]),
 # Upper T can feed right diode or lower branch; middle T avoids east bomb;
 # lower T feeds two bulbs. Four bulbs total, best < four.
 ('hard',3,4,5,[S('source',1,0),S('straight',1,1),S('tee',1,2),S('diode',1,3),S('bulb',1,4),S('bulb',0,2,3),S('tee',2,2),S('bomb',2,3),S('tee',3,2),S('bulb',3,1,2),S('bulb',3,3)]),
]
ORDER='NESW';BASE={'source':'E','bulb':'W','straight':'NS','elbow':'NE','tee':'NEW','diode':'EW','bomb':'NESW'}
DIR={'N':(-1,0,'S'),'E':(0,1,'W'),'S':(1,0,'N'),'W':(0,-1,'E')}
EDITABLE={'straight','elbow','tee'}

def ports(t,k):return {ORDER[(ORDER.index(d)+k)%4] for d in BASE[t]}
def solve(cells):
    mp={(r,c):(t,k) for t,r,c,k in cells}
    source=next((r,c) for t,r,c,k in cells if t=='source')
    seen={source};q=collections.deque([source])
    while q:
        r,c=q.popleft();t,k=mp[r,c]
        if t in ('bulb','bomb'):continue
        permitted={ORDER[(1+k)%4]} if t=='diode' else ports(t,k)
        for d in permitted:
            dr,dc,back=DIR[d];pos=(r+dr,c+dc)
            if pos in mp and pos not in seen:
                nt,nk=mp[pos]
                if back in ports(nt,nk) and (nt!='diode' or back==ORDER[(3+nk)%4]):
                    seen.add(pos);q.append(pos)
    bombs=sum(t=='bomb' and (r,c) in seen for t,r,c,k in cells)
    powered=sum(t=='bulb' and (r,c) in seen for t,r,c,k in cells)
    return (0 if bombs else powered),bool(bombs),powered

rng=random.Random(2008)
levels=[]
for difficulty,num,rows,cols,cells in entries:
    sorted_indices=sorted((i for i,x in enumerate(cells) if x[0] in EDITABLE),key=lambda i:(cells[i][1],cells[i][2]))
    n=len(sorted_indices)
    table=[];maxscore=-1;state_bomb=0
    for rotations in itertools.product(range(4),repeat=n):
        test=[x[:] for x in cells]
        for i,k in zip(sorted_indices,rotations):test[i][3]=k
        score,danger,raw=solve(test)
        table.append((rotations,score,danger))
        if danger:state_bomb+=1
        maxscore=max(maxscore,score)
    bulbs=sum(x[0]=='bulb' for x in cells)
    print(difficulty,num,'editable',n,'max',maxscore,'bulbs',bulbs,'danger states',state_bomb)
    assert maxscore >0, 'unwinnable'
    assert maxscore < bulbs if difficulty=='hard' else maxscore == bulbs
    if difficulty!='easy':assert state_bomb>0 or difficulty=='medium' and num==1
    optimal=[rots for rots,score,bomb in table if score==maxscore]
    target={'easy':{1:3,2:4,3:5},'medium':{1:5,2:6,3:6},'hard':{1:4,2:5,3:6}}[difficulty][num]
    samples=[]
    for _ in range(500):
        initial=tuple(rng.randrange(4) for _ in sorted_indices)
        tr=[x[:] for x in cells]
        for idx,k in zip(sorted_indices,initial):tr[idx][3]=k
        if solve(tr)[0]!=0:continue
        turns=min(sum((a-b)%4 for a,b in zip(solution,initial)) for solution in optimal)
        if turns<3 or turns>8:continue
        # choose scrambles with 3-8 clockwise 90 degree operations, minimize wasted input.
        samples.append((abs(turns-target),rng.random(),initial,turns))
    assert samples,(difficulty,num,'scramble')
    _,_,start,minmoves=min(samples)
    for idx,k in zip(sorted_indices,start):cells[idx][3]=k
    assert solve(cells)[0]==0
    spec=dict(id=f'{difficulty}-{num}',difficulty=difficulty,number=num,rows=rows,cols=cols,goal='score' if difficulty=='hard' else 'connect',cells=cells,maxPossible=maxscore,features=sorted({t for t,r,c,k in cells if t in ('diode','bomb')}))
    print('  chosen',start,'min moves',minmoves,'features',spec['features'])
    levels.append(spec)
assert len(levels)==9
(ROOT/'level_data.json').write_text(json.dumps(levels,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
(ROOT/'static/levels.js').write_text('/* NeuroCircuit v0.5 - compact puzzles and fixed directional wires. */\nwindow.NC_LEVELS = '+json.dumps(levels,ensure_ascii=False,separators=(',',':'))+';\n',encoding='utf-8')
