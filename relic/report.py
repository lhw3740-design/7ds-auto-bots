"""Rebuild local relic inventory and Markdown report from observed events only."""
import collections,json,re,tempfile
from pathlib import Path

LABELS={'max':'최대','upgraded':'강화됨','would_upgrade':'강화 가능','insufficient':'재료 부족',
        'unreadable':'판독 미확인','budget':'골드 한도','disabled':'버튼 비활성','locked':'강화 미개방',
        'unknown':'미확인'}
SIDES={'ordinary':'일반','ancient':'고대','unknown':'구분 미확인'}

def relic_key(text):return re.sub(r'[^0-9A-Za-z가-힣]', '', text)

def skip_reason(state):
    if state.get('status')=='unreadable':return 'unreadable'
    counts=state.get('counts',[])
    if any(c is not None and c[0]<c[1] for c in counts):return 'insufficient'
    if len(counts)!=4 or any(c is None for c in counts):return 'unreadable'
    if state.get('gold') is None or state.get('cost') is None:return 'unreadable'
    if not state.get('enabled'):return 'disabled'
    return 'budget'

def build(events):
    heroes={};relics={};progress={};sessions=collections.OrderedDict();pending={}
    for e in events:
        kind=e.get('event');session=e.get('session','unknown');hero=e.get('hero')
        if hero:hero=re.sub(r'[\s\[\]()「」<>【】『』!！]','',hero)
        sessions.setdefault(session,{'upgrades':0,'gold_spent':0})
        if session!=progress.get('session'):progress={'session':session,'state':'observed','heroes_completed':0}
        progress['updated']=e.get('time','')
        if hero:
            heroes.setdefault(hero,{'name':hero,'relics':[],'feature':None})
            progress['current_hero']=hero
        if kind=='run_started':progress.update(state='running',mode=e.get('mode'),limits=e.get('limits',{}),reason=None)
        if kind=='hero':progress.update(state='running',index=e.get('index'))
        if kind=='hero_complete':progress['heroes_completed']=e.get('completed',0)
        if kind in ('finished','stopped','error'):
            progress.update(state={'finished':'finished','stopped':'stopped','error':'error'}[kind],reason=e.get('reason',e.get('message')),
                            heroes_completed=e.get('heroes',progress.get('heroes_completed',0)))
        if kind=='no_relic_feature' and hero:heroes[hero]['feature']=False
        if kind=='relic_unavailable' and hero:
            heroes[hero].setdefault('unavailable',[])
            if e.get('side') not in heroes[hero]['unavailable']:heroes[hero]['unavailable'].append(e.get('side'))
        name=relic_key(e.get('relic') or (e.get('before') or {}).get('relic') or '')
        if not name:continue
        side=e.get('side','unknown')
        # Names identify shared relics across hero variants. Explicit observed
        # side fills missing metadata; a locked preview must not change its side.
        key=name
        r=relics.setdefault(key,{'name':name,'side':side,'crafted':None,'heroes':[],'stages':{},'updated':e.get('time','')})
        if side and side!='unknown' and r['side']=='unknown':r['side']=side
        r['updated']=e.get('time','')
        if hero:
            if hero not in r['heroes']:r['heroes'].append(hero)
            if key not in heroes[hero]['relics']:heroes[hero]['relics'].append(key)
            heroes[hero]['feature']=True
        if kind=='relic_observed':r['crafted']=e.get('crafted')
        if kind=='unowned_relic':r['crafted']=False
        if kind in ('max','enhancement_not_open','would_upgrade','skip_materials_or_budget','upgraded'):r['crafted']=True
        stage=e.get('stage')
        if stage:
            st=r['stages'].setdefault(str(stage),{'status':'unknown'})
            if kind=='max':st['status']='max'
            elif kind=='enhancement_not_open':st['status']='locked'
            elif kind=='would_upgrade':st['status']='would_upgrade'
            elif kind=='skip_materials_or_budget':st['status']=skip_reason(e.get('before',{}))
            elif kind=='upgraded':st['status']='max' if e.get('after',{}).get('status')=='max' else 'upgraded'
            elif kind in ('stage_not_open','upgrade_unconfirmed'):st['status']='unknown'
            if 'before' in e:st['materials']=e['before'].get('counts');st['next_gold_cost']=e['before'].get('cost')
            if e.get('screenshot'):st['screenshot']=e['screenshot']
        if kind=='upgrade_pending':pending[(session,name,stage)]=True
        if kind=='upgraded':
            pending.pop((session,name,stage),None)
            sessions[session]['upgrades']+=1;sessions[session]['gold_spent']+=(e.get('before') or {}).get('cost',0)
    # Drop no-side legacy records only when a newer explicit record superseded them by name.
    made=[r for r in relics.values() if r['crafted'] is True]
    full=[r for r in made if len(r['stages'])==3 and all(s['status']=='max' for s in r['stages'].values())]
    summary={'heroes_checked':len(heroes),'relics_seen':len(relics),'crafted':len(made),
             'uncrafted':sum(r['crafted'] is False for r in relics.values()),'craft_unknown':sum(r['crafted'] is None for r in relics.values()),
             'fully_enhanced':len(full),'no_feature':sum(h['feature'] is False for h in heroes.values()),
             'blocked_materials':sum(any(s['status']=='insufficient' for s in r['stages'].values()) for r in made),
             'locked_enhancement':sum(any(s['status']=='locked' for s in r['stages'].values()) for r in made),
             'upgrades':sum(x['upgrades'] for x in sessions.values()),'gold_spent':sum(x['gold_spent'] for x in sessions.values()),
             'unconfirmed_spends':len(pending)}
    return dict(summary=summary,progress=progress,heroes=list(heroes.values()),relics=list(relics.values()),sessions=sessions)

def esc(text):return str(text).replace('|','\\|').replace('\n',' ')
def markdown(data):
    s=data['summary'];p=data['progress'];state={'running':'진행 중','finished':'종료','stopped':'중지','error':'오류','observed':'확인 기록'}.get(p.get('state'),'확인 기록')
    lines=['# 성물 제작·강화 현황','',f"상태: **{state}** · 갱신: {p.get('updated','기록 없음')}",
           f"현재 영웅: {p.get('current_hero','-')} · 이번 실행 완료 {p.get('heroes_completed',0)}명",'',
           '> 실제로 확인한 영웅·성물만 집계합니다. 목록 탐색이 끝나기 전에는 전체 보유 현황이 아닙니다. 제작하지 않은 성물을 이 봇이 새로 만들지는 않습니다.','',
           '| 확인 영웅 | 제작 완료 성물 | 미제작 | 제작 미확인 | 3항목 최대 | 재료 부족 | 강화 미개방 |',
           '|---:|---:|---:|---:|---:|---:|---:|',
           f"| {s['heroes_checked']} | {s['crafted']} | {s['uncrafted']} | {s['craft_unknown']} | {s['fully_enhanced']} | {s['blocked_materials']} | {s['locked_enhancement']} |",'',
           f"확인된 자동 강화 **{s['upgrades']}회**, 골드 사용 **{s['gold_spent']:,}** · 결과 미확인 소비 **{s['unconfirmed_spends']}건**",'']
    if p.get('reason'):lines += ['종료/중지 사유: '+esc(p['reason']),'']
    lines += ['## 성물별 현황','','같은 성물을 공유하는 영웅은 한 성물로 묶습니다. 세 칸은 왼쪽부터 강화 항목 1·2·3입니다.','',
              '| 구분 | 성물 | 제작 | 강화 1 | 강화 2 | 강화 3 | 영웅 |','|---|---|---|---|---|---|---|']
    for r in data['relics']:
        st=[LABELS.get(r['stages'].get(str(i),{}).get('status','unknown'),'미확인') for i in (1,2,3)]
        lines.append('| '+' | '.join(map(esc,[SIDES.get(r['side'],'미확인'),r['name'],{True:'완료',False:'미제작',None:'미확인'}[r['crafted']],*st,', '.join(r['heroes'])]))+' |')
    lines+=['','## 부족 재료·미확인 항목','','수량은 화면 OCR 판독입니다. 재료 이름이 확인되지 않은 칸은 번호로 표시합니다.','']
    for r in data['relics']:
        for stage,st in r['stages'].items():
            if st['status'] not in ('insufficient','unreadable','budget','disabled','unknown'):continue
            counts=st.get('materials') or []
            desc=[]
            for i,c in enumerate(counts,1):
                desc.append(f"재료{i} {c[0]}/{c[1]}"+(f" (부족 {c[1]-c[0]})" if c[0]<c[1] else '') if c else f'재료{i} 미확인')
            lines.append(f"- **{esc(r['name'])} · 강화 {stage}**: {LABELS[st['status']]} — "+(', '.join(desc) or '별도 화면 확인 필요'))
    lines+=['','## 성물 기능이 없는 영웅','']
    lines.extend('- '+esc(h['name']) for h in data['heroes'] if h['feature'] is False)
    lines+=['','원본: `events.jsonl`, `frames/`. 자동 실행 중에도 이 보고서는 갱신됩니다.','']
    return '\n'.join(lines)

def generate(folder):
    folder=Path(folder);path=folder/'events.jsonl';events=[]
    if path.exists():
        for line in path.read_text().splitlines():
            try:events.append(json.loads(line))
            except json.JSONDecodeError:continue
    data=build(events)
    for name,content in [('report.json',json.dumps(data,ensure_ascii=False,indent=2)+'\n'),('report.md',markdown(data))]:
        p=folder/name
        # CLI report queries can run while the bot updates its live report.
        with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=folder,prefix='.'+name+'-',suffix='.tmp',delete=False) as f:
            f.write(content);t=Path(f.name)
        try:t.replace(p)
        finally:t.unlink(missing_ok=True)
    return data
