#!/usr/bin/env python3
"""Owned holy-relic enhancement, in the current hero-detail order (1080x1920)."""
import argparse,datetime,fcntl,json,os,re,subprocess,sys,tempfile,time
from pathlib import Path
import numpy as np
from PIL import Image
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from pybattle.core import Bot as Device, Stop, compare
import importlib.util
_report_spec=importlib.util.spec_from_file_location('relic_report',Path(__file__).with_name('report.py'))
report=importlib.util.module_from_spec(_report_spec);_report_spec.loader.exec_module(report)
HERE=Path(__file__).resolve().parent


def ocr(images):
    binary=ROOT/'.cache/scene-ocr';source=ROOT/'tools/scene_ocr.swift'
    if not binary.exists() or binary.stat().st_mtime<source.stat().st_mtime:
        binary.parent.mkdir(exist_ok=True)
        subprocess.run(['swiftc',str(source),'-o',str(binary)],check=True,capture_output=True,timeout=90)
    with tempfile.TemporaryDirectory(prefix='relic-ocr-') as d:
        paths=[]
        for i,image in enumerate(images):
            p=Path(d)/(str(i)+'.png');image.convert('RGB').save(p);paths.append(str(p))
        result=subprocess.run([str(binary),*paths],capture_output=True,text=True,check=True,timeout=30)
        return [json.loads(line)['rows'] for line in result.stdout.splitlines()]


def texts(rows):return ' '.join(r['text'] for r in rows)
def norm(text):return re.sub(r'\s','',text)
def enhancement_name(image,expected='',initial=''):
    expected=report.relic_key(expected)
    name=report.relic_key(initial)
    if len(name)>=3 and (not expected or name==expected):return name
    box=(260,860,820,935)
    for scale in (2,3,4,5):
        rows=ocr([image.crop(box).resize(((box[2]-box[0])*scale,(box[3]-box[1])*scale))])[0]
        name=report.relic_key(texts(rows))
        if len(name)>=3 and (not expected or name==expected):return name
    return ''

def number(rows):
    values=[int(r['text'].replace(',','').replace(' ','')) for r in rows
            if r['confidence']>=.9 and re.fullmatch(r'[\d, ]+',r['text'])]
    return values[0] if len(values)==1 else None

def ratio(rows):
    values=[]
    for r in rows:
        m=re.fullmatch(r'(\d[\d,]*)\s*/\s*(\d[\d,]*)',r['text'].strip())
        if m and r['confidence']>=.9:values.append(tuple(int(v.replace(',','')) for v in m.groups()))
    return values[0] if len(values)==1 and values[0][1]>0 else None

def affordable(counts,gold,cost,enabled,reserve,budget):
    return (len(counts)==4 and all(c is not None and c[0]>=c[1]>0 for c in counts)
            and gold is not None and cost is not None and 0<cost<=budget
            and gold-cost>=reserve and enabled)


def other_bots():
    ps=subprocess.check_output(['ps','-ax','-o','pid=,command='],text=True)
    return [l for l in ps.splitlines() if int(l.strip().split(None,1)[0])!=os.getpid()
            and (re.search(r'(?:daily_bot|bot)\.py\s+run\b',l) or re.search(r'(?:RatBot|SurtBot)\.exe',l)
                 or 'hraesvelgr_run.py' in l)]


class Relic(Device):
    NAME='성물 강화'
    def __init__(self,args):
        self.args=args;self.here=str(HERE);self.frames=str(HERE/'frames');self.stop_path=str(HERE/'stop')
        self.log_path=str(HERE/'log.txt');self.scr=None;self.tpl={};self.anchors={};self.mem={};self.last_ar=0
        Path(self.frames).mkdir(exist_ok=True)
        self.spent=0;self.upgrades=0;self.events=HERE/'events.jsonl'
        self.session=datetime.datetime.now().strftime('%Y%m%d-%H%M%S')
        self.visited=set();self.visited_relics=set();self.context={};self.next_pending=False;self.stop_reason='manual_or_time_limit'
        self.checkpoint=HERE/'checkpoint.json'
        if getattr(args,'resume',False) and self.checkpoint.exists():
            saved=json.loads(self.checkpoint.read_text())
            if saved.get('status')=='finished':raise RuntimeError('완료된 실행입니다. 새로 시작할 때 --resume을 빼세요.')
            self.next_pending=saved.get('next_pending',False)
            self.session=saved['session'];self.visited=set(saved.get('completed_heroes',[]))
            self.visited_relics={report.relic_key(r) for r in saved.get('completed_relics',[])};self.spent=saved.get('gold_spent',0);self.upgrades=saved.get('upgrades',0)
        if getattr(args,'resume',False) and self.events.exists():
            # Journal is authoritative if the process stopped between writing a
            # successful result and updating the navigation checkpoint.
            successes=[]
            for line in self.events.read_text().splitlines():
                try:e=json.loads(line)
                except json.JSONDecodeError:continue
                if e.get('session')==self.session and e.get('event')=='upgraded':successes.append(e)
            self.upgrades=len(successes);self.spent=sum(e['before']['cost'] for e in successes)
        self.completed_relics=set(self.visited_relics)
        self.resume_phase=saved.get('status') if getattr(args,'resume',False) and self.checkpoint.exists() else None

    def save_checkpoint(self,status='working'):
        state=dict(session=self.session,status=status,completed_heroes=sorted(self.visited),completed_relics=sorted(self.completed_relics),
                   gold_spent=self.spent,upgrades=self.upgrades,current=self.context.get('hero'),next_pending=self.next_pending)
        p=self.checkpoint;t=p.with_suffix('.tmp');t.write_text(json.dumps(state,ensure_ascii=False,indent=2)+'\n');t.replace(p)

    def event(self,kind,**fields):
        if kind=="hero":self.context={"hero":fields["hero"]}
        row=dict(time=datetime.datetime.now().astimezone().isoformat(),session=self.session,event=kind,**{**self.context,**fields})
        with self.events.open('a') as f:f.write(json.dumps(row,ensure_ascii=False)+'\n')
        self.log(kind+' '+json.dumps(fields,ensure_ascii=False))
        report.generate(HERE)

    def check_stop(self):
        super().check_stop()
        if time.monotonic()>self.deadline:self.stop_reason='time_limit';raise Stop()

    def image(self):return Image.fromarray(self.scr.astype('uint8'))
    def read(self,box,scale=2):return ocr([self.image().crop(box).resize(((box[2]-box[0])*scale,(box[3]-box[1])*scale))])[0]
    def sleeping(self):
        ref=np.asarray(Image.open(HERE/'anchors/sleep_message.png').convert('RGB'),dtype=np.float32)
        n,d=compare(self.scr[870:923,265:820],ref)
        if n<.75 or d>50:return False
        message=norm(texts(self.read((250,860,830,935),2)))
        return '깨워서' in message and '절전모드해제' in message

    def refresh(self,delay=.5):
        time.sleep(delay);self.grab()
        if self.sleeping():
            self.snap('sleep_overlay');self.tap(540,650,'호크 절전 화면 해제')
            time.sleep(1);self.grab()
        return self.image()

    def hero_menu(self):
        hits=0
        for name,box in [('hero_ultimate_button',(500,1740,590,1820)),('hero_equipment_button',(660,1740,750,1820))]:
            p=HERE/'anchors'/(name+'.png')
            ref=np.asarray(Image.open(p).convert('RGB'),dtype=np.float32)
            x0,y0,x1,y1=box;n,d=compare(self.scr[y0:y1,x0:x1],ref)
            hits+=int(n>.9 and d<25)
        return hits==2

    def page(self):
        # Two invariant menu icons remain readable during character animation.
        if self.hero_menu():return 'hero'
        # Completing all three stages overlays the title with a growth-point
        # reward. The result's confirmation button remains unchanged.
        ref=np.asarray(Image.open(HERE/'anchors/result_confirm.png').convert('RGB'),dtype=np.float32)
        n,d=compare(self.scr[1715:1795,440:640],ref)
        if n>.9 and d<25:return 'enhance_result'
        # Every navigation step is gated by exact UI words in the observed area.
        header=norm(texts(self.read((300,120,800,235))))
        if '강화완료' in header:return 'enhance_result'
        row=norm(texts(self.read((0,1700,1080,1900))))
        if '강화' in row and '진각성' in row and '필살기' in row and '장비' in row:return 'hero'
        if '성물해제' in row or '성물착용' in row or '성물등록' in row:return 'relic'
        if '성물제작' in row:return 'unowned'
        empty=norm(texts(self.read((270,1620,820,1730),2)))
        if '등록된성물이없습니다' in empty:return 'relic_empty'
        mid=norm(texts(self.read((0,1120,1080,1255))))
        if all(w in mid for w in ('의상','무기','뷰티')):return 'costume'
        panel=norm(texts(self.read((250,1480,850,1660))))
        if '성물강화를완료했습니다' in panel or '필요재료' in panel:return 'enhance'
        return 'unknown'

    def ensure(self,page):
        for _ in range(5):
            self.check_stop();self.refresh()
            if self.page()==page:return
        self.snap('unknown_'+page);raise RuntimeError('expected '+page+', observed '+self.page())

    def navigate_to(self,source,target,x,y,label):
        for attempt in range(3):
            self.refresh(.3);p=self.page()
            if p==target:return
            if p!=source:
                self.ensure(target);return
            self.tap(x,y,label+(' (다시)' if attempt else ''))
            for _ in range(5):
                self.refresh(.5)
                if self.page()==target:return
        self.snap('navigation_not_changed');raise RuntimeError('navigation failed: '+source+' → '+target)

    def next_hero(self,hero):
        for attempt in range(3):
            self.ensure('hero');self.tap(1020,268,'목록 순서의 다음 영웅'+(' (다시)' if attempt else ''))
            self.refresh(.8)
            if self.hero_identity()!=hero:return True
        self.snap('next_hero_unchanged');return False

    def hero_identity(self):
        rows=self.read((285,190,915,345),2)
        name=norm(texts(rows))
        if len(name)<4:raise RuntimeError('hero title unreadable')
        name=name.replace('(','[').replace(')',']')
        # Full title distinguishes alternate versions of the same character.
        return name

    def return_hero(self):
        for _ in range(4):
            self.refresh();p=self.page()
            if p=='hero':return
            if p=='unknown':
                # Wait through the screen transition without an unverified back.
                time.sleep(.7);continue
            if p not in ('enhance','relic','costume','unowned','relic_empty'):raise RuntimeError('unexpected page during return: '+p)
            self.back('성물 확인 뒤 영웅 상세 복귀');time.sleep(.7)
        self.ensure('hero')

    def open_relic(self):
        self.navigate_to('hero','costume',885,1790,'옷장')
        # Some new heroes have no relic feature at all. Never tap their store.
        label=norm(texts(self.read((910,1060,1040,1110),3)))
        if label!='성물':return False
        self.tap(975,1020,'성물');self.refresh(2)
        if self.page() not in ('relic','unowned','relic_empty'):self.ensure('relic')
        return True

    def relic_identity(self):
        for scale in (3,4,2):
            name=report.relic_key(texts(self.read((350,1350,825,1435),scale)))
            if len(name)>=3:return name
        self.refresh(.7)
        return report.relic_key(texts(self.read((300,1365,850,1430),4)))

    def stages_on_display(self):
        # Match the metal ornament, masking out the changing rank/lock center.
        # Purple backgrounds can be brighter than real icons on the other side.
        ref=np.asarray(Image.open(HERE/'anchors/stage_ring.png').convert('RGB'),dtype=np.float32).mean(2)
        yy,xx=np.ogrid[-55:55,-55:55]
        mask=(xx*xx+yy*yy>32**2)&(xx*xx+yy*yy<54**2)
        a=ref[mask];a=a-a.mean();candidates=[]
        for centers in ((95,205,315),(755,865,975)):
            scores=[]
            for x in centers:
                matches=[]
                for dy in range(-6,7,2):
                    b=self.scr[970+dy:1080+dy,x-55:x+55].mean(2)[mask];b=b-b.mean()
                    matches.append(float(a@b/(np.linalg.norm(a)*np.linalg.norm(b)+1e-9)))
                scores.append(max(matches)+(1 if self.locked_icon(x) else 0))
            candidates.append((sum(scores),centers))
        score,centers=max(candidates)
        if score<.65:raise RuntimeError('성물 강화 아이콘 위치 확인 실패')
        return centers

    def locked_icon(self,x):
        path=HERE/'anchors/locked_icon.png'
        if not path.exists():return False
        ref=np.asarray(Image.open(path).convert('RGB'),dtype=np.float32)
        n,m=compare(self.scr[1003:1047,x-23:x+23],ref)
        if n>.80 and m<25:return True
        return any(compare(self.scr[1003+dy:1047+dy,x-23+dx:x+23+dx],ref)[0]>.90
                   for dx in (-4,-2,0,2,4) for dy in (-6,-4,-2,0,2,4,6))

    def max_icon(self,x):
        a=self.scr[1003:1047,x-25:x+25]
        return ((a[...,0]>140)&(a[...,2]>160)&(a[...,2]>a[...,1]*1.2)).mean()>.24

    def enhancement_stats(self):
        image=self.image()
        for scale in (3,2,4,5):
            cols=ocr([image.crop(b).resize(((b[2]-b[0])*scale,(b[3]-b[1])*scale))
                      for b in ((555,1320,690,1500),(730,1320,870,1500))])
            values=[int(r['text'].replace(',','')) for rs in cols for r in rs
                    if r['confidence']>=.9 and re.fullmatch(r'\d[\d,]*',r['text'])]
            if len(values)==6:return values
        return []

    def enhance_state(self,ensure=True):
        if ensure:self.ensure('enhance')
        rows=self.read((300,1560,820,1660),2)
        if '성물강화를완료했습니다' in norm(texts(rows)):return {'status':'max'}
        image=self.image()
        # Count row must be separately enlarged; full-screen OCR loses italic digits.
        boxes=[(x,1624,x+111,1674) for x in (308,427,546,665)]
        boxes += [(702,10,928,62),(445,1777,725,1860),(185,1320,865,1500),(260,860,820,935)]
        crops=[image.crop(b).resize(((b[2]-b[0])*4,(b[3]-b[1])*4)) for b in boxes]
        data=ocr(crops)
        counts=[ratio(r) for r in data[:4]]
        # Italic slashes occasionally disappear at one OCR scale. Re-read the
        # observed crop; never infer a missing separator or quantity digit.
        for scale in (3,5):
            missing=[i for i,c in enumerate(counts) if c is None]
            if not missing:break
            retry=ocr([image.crop(boxes[i]).resize(((boxes[i][2]-boxes[i][0])*scale,(boxes[i][3]-boxes[i][1])*scale)) for i in missing])
            for i,rows in zip(missing,retry):
                if (value:=ratio(rows)) is not None:counts[i]=value;data[i]=rows
        red=self.scr[1627:1674,308:777]
        red_pixels=int(((red[...,0]>140)&(red[...,0]>red[...,1]*1.8)&(red[...,0]>red[...,2]*1.5)).sum())
        background=self.scr[1775:1798,500:700]
        enabled=float(np.ptp(background,axis=2).mean())>25 and float(background[...,1].mean())>65
        stats=self.enhancement_stats()
        name=enhancement_name(image,self.context.get('relic') or '',texts(data[7]))
        short=any(c is not None and c[0]<c[1] for c in counts)
        return dict(status='insufficient' if short or (not enabled and red_pixels>=15) else 'ready' if len(stats)==6 and name else 'unreadable',counts=counts,gold=number(data[4]),cost=number(data[5]),
                    stats=stats,
                    relic=name,enabled=enabled,red_pixels=red_pixels,raw=[[r['text'] for r in rs] for rs in data[:6]])

    def pending_upgrade(self):
        pending={}
        if not self.events.exists():return None
        for line in self.events.read_text().splitlines():
            try:e=json.loads(line)
            except json.JSONDecodeError:continue
            if e.get('session')!=self.session:continue
            key=(e.get('relic'),e.get('stage'))
            if e.get('event')=='upgrade_pending':pending[key]=e
            elif e.get('event')=='upgraded':pending.pop(key,None)
        if len(pending)>1:raise RuntimeError('결과 미확인 강화가 여러 건 남음 → 수동 확인 필요')
        return next(iter(pending.values()),None)

    def resume_upgrade(self,pending):
        self.context={k:pending[k] for k in ('hero','side','relic') if k in pending}
        before=dict(pending['before'])
        expected=report.relic_key(pending.get('relic') or '')
        if not before.get('relic'):
            proof=Path(pending.get('screenshot') or '')
            # Repair legacy blank-name records only from their saved pre-spend
            # image, never by assuming the currently displayed relic is right.
            if not expected or not proof.is_file() or enhancement_name(Image.open(proof),expected)!=expected:
                raise RuntimeError('미확인 강화의 원본 성물명 검증 실패')
            before['relic']=expected
            self.event('pending_identity_recovered',stage=pending['stage'],screenshot=str(proof))
        if expected and before['relic']!=expected:raise RuntimeError('미확인 강화 성물명 불일치')
        self.refresh()
        if self.page()=='enhance':
            # The user may have dismissed the result and selected another
            # enhancement while stopped. Restore the original INFO tab only.
            if enhancement_name(self.image(),before['relic'])!=before['relic']:
                raise RuntimeError('강화 복구 화면의 성물명 불일치')
            self.tap((410,540,670)[pending['stage']-1],780,'미확인 강화의 원래 항목 선택(소비 없음)')
            self.ensure('enhance')
        self.finish_upgrade(before,pending['hero'],pending['stage'])

    def result_matches(self,before):
        name=report.relic_key(texts(self.read((300,1010,825,1100),3)))
        if name!=before.get('relic') or len(before.get('stats',[]))!=6:return False
        image=self.image()
        for scale in (3,2,4,5):
            cols=ocr([image.crop(b).resize(((b[2]-b[0])*scale,(b[3]-b[1])*scale))
                      for b in ((380,1200,560,1510),(715,1200,920,1510))])
            values=[int(r['text'].replace(',','')) for rs in cols for r in rs
                    if r['confidence']>=.9 and re.fullmatch(r'\d[\d,]*',r['text'])]
            if len(values)==6 and sorted(values)==sorted(before['stats']):return True
        return False

    def finish_upgrade(self,before,hero,stage):
        # This function never taps the price button. It is also used to recover
        # the already-successful operation after an interrupted result screen.
        acknowledged=False
        for _ in range(20):
            self.refresh(.6);page=self.page()
            if page=='enhance_result':
                if not acknowledged and self.result_matches(before):
                    self.event('upgrade_result_verified',hero=hero,stage=stage,screenshot=self.snap('upgrade_result_verified'))
                    self.tap(540,1755,'성물 강화 완료 확인(재소비 없음)');acknowledged=True
                continue
            if page=='enhance':
                after=self.enhance_state(ensure=False)
                if after['status']=='max':
                    gold=number(self.read((702,10,928,62),4))
                    if gold!=before['gold']-before['cost']:continue
                elif after['gold']==before['gold']-before['cost'] and after['stats']!=before['stats']:gold=after['gold']
                else:continue
                self.spent+=before['cost'];self.upgrades+=1;self.save_checkpoint()
                self.event('upgraded',hero=hero,stage=stage,before=before,after=after,gold_after=gold,screenshot=self.snap('upgraded'))
                return
        self.stop_reason='강화 결과 미확인: 추가 소비 없이 중지'
        self.event('upgrade_unconfirmed',hero=hero,stage=stage,screenshot=self.snap('upgrade_unconfirmed'))
        raise Stop()

    def upgrade(self,hero,stage):
        before=self.enhance_state();shot=self.snap('before_stage_'+str(stage))
        if before['status']=='max':self.event('max',hero=hero,stage=stage);return
        expected=getattr(self,'context',{}).get('relic')
        if not before.get('relic') or len(before.get('stats',[]))!=6 or (expected and before['relic']!=expected):
            before={**before,'status':'unreadable'}
        can=affordable(before['counts'],before['gold'],before['cost'],before['enabled'],self.args.reserve_gold,self.args.gold_budget-self.spent)
        if before['status']!='ready' or not can:
            self.event('skip_materials_or_budget',hero=hero,stage=stage,before=before,screenshot=shot);return
        if self.args.command!='run':
            self.event('would_upgrade',hero=hero,stage=stage,before=before,screenshot=shot);return
        if self.upgrades>=self.args.max_upgrades:raise Stop()
        # Re-read everything immediately before spending; an unknown count never authorizes a tap.
        self.refresh();check=self.enhance_state()
        if any(before[k]!=check[k] for k in ('counts','gold','cost','stats','relic','enabled')):
            self.event('unstable_before_spend',hero=hero,stage=stage);raise Stop()
        self.save_checkpoint()
        self.event('upgrade_pending',hero=hero,stage=stage,before=before,screenshot=shot)
        self.tap(540,1815,'재료·골드 확인 후 성물 강화 1회')
        self.finish_upgrade(before,hero,stage)
        return self.upgrade(hero,stage)

    def inspect_hero(self,hero):
        if not self.open_relic():
            self.event('no_relic_feature',hero=hero);self.return_hero();return
        self.refresh(2)
        # Select informational previews only; NEVER press equip/register/create.
        # Left is the ordinary relic, right can be an owned ancient relic.
        for side,x in (("ordinary",180),("ancient",880)):
            self.tap(x,780,"성물 정보 선택: "+side);self.refresh(1.5)
            p=self.page()
            title=self.relic_identity()
            self.context={'hero':hero,'side':side,'relic':title or None}
            if p=='relic_empty':
                self.event('relic_unavailable',hero=hero,side=side,relic=None,screenshot=self.snap('preview_unavailable'));continue
            if p=='unowned':
                self.event('unowned_relic',hero=hero,side=side,relic=title or None,screenshot=self.snap('unowned'));continue
            if p!='relic':
                self.event('unavailable_relic_preview',hero=hero,side=side,screenshot=self.snap('preview_unavailable'))
                raise Stop()
            if not title:raise RuntimeError('성물 이름 확인 실패')
            if title in self.visited_relics:
                self.event('shared_relic_already_checked',hero=hero,relic=title);continue
            self.event('relic_observed',hero=hero,side=side,relic=title,crafted=True,screenshot=self.snap('relic_observed'))
            centers=self.stages_on_display()
            self.visited_relics.add(title)
            for stage,cx in enumerate(centers,1):
                self.refresh()
                if self.locked_icon(cx):self.event('enhancement_not_open',hero=hero,stage=stage,relic=title);continue
                if self.max_icon(cx):self.event('max',hero=hero,stage=stage,relic=title);continue
                self.tap(cx,1025,'성물 강화 항목 '+str(stage))
                self.refresh(1)
                if self.page()!='enhance':
                    toast=norm(texts(self.read((180,795,920,880))))
                    if '개방되지않았습니다' in toast:
                        self.event('enhancement_not_open',hero=hero,stage=stage,relic=title);continue
                    if '더이상강화할수없습니다' in toast:
                        self.event('max',hero=hero,stage=stage,relic=title);continue
                    self.event('stage_not_open',hero=hero,stage=stage,screenshot=self.snap('stage_not_open'));continue
                self.upgrade(hero,stage)
                self.back('성물 강화 항목 확인 완료');self.ensure('relic')
        self.return_hero()

    def run_batch(self):
        self.deadline=time.monotonic()+self.args.max_minutes*60
        if self.args.resume:
            pending=self.pending_upgrade()
            if pending:
                self.resume_upgrade(pending)
            self.return_hero()
        self.ensure('hero')
        if self.args.resume and self.next_pending and self.hero_identity() in self.visited:
            self.tap(1020,268,'재개: 완료한 영웅 다음으로');self.refresh(.7)
        self.event('run_started',mode=self.args.command,limits={'heroes':self.args.max_heroes,'upgrades':self.args.max_upgrades,
                   'gold_budget':self.args.gold_budget,'reserve_gold':self.args.reserve_gold},resume=self.args.resume)
        self.save_checkpoint()
        for _ in range(self.args.max_heroes):
            self.check_stop();self.ensure('hero');hero=self.hero_identity()
            if hero in self.visited:
                self.event('end_of_list',hero=hero);break
            self.event('hero',index=len(self.visited)+1,hero=hero)
            self.inspect_hero(hero)
            self.visited.add(hero);self.completed_relics=set(self.visited_relics)
            self.context={'hero':hero}
            self.next_pending=True
            self.event('hero_complete',hero=hero,completed=len(self.visited));self.save_checkpoint('hero_complete')
            changed=self.next_hero(hero)
            self.next_pending=False;self.save_checkpoint()
            if not changed:self.stop_reason='다음 영웅 이동 확인 실패';raise Stop()
        else:
            self.stop_reason='hero_limit';raise Stop()
        self.context={};self.save_checkpoint('finished')
        self.event('finished',heroes=len(self.visited),upgrades=self.upgrades,gold_spent=self.spent,reason='목록 탐색 완료')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('command',choices=['inspect','scan','run','report'])
    p.add_argument('--resume',action='store_true',help='중단한 실행의 기록·골드 한도를 이어감')
    p.add_argument('--max-heroes',type=int,default=300)
    p.add_argument('--max-upgrades',type=int,default=300)
    p.add_argument('--gold-budget',type=int,default=100_000_000)
    p.add_argument('--reserve-gold',type=int,default=10_000_000)
    p.add_argument('--max-minutes',type=int,default=120)
    args=p.parse_args()
    if min(args.max_heroes,args.max_upgrades,args.gold_budget,args.max_minutes)<=0 or args.reserve_gold<0:p.error('limits must be positive')
    if args.command=='report':
        print(report.markdown(report.generate(HERE)));return
    lock=(HERE/'run.lock').open('w');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    if other_bots():raise SystemExit('다른 봇 실행 중 → 중지 후 실행')
    b=Relic(args);b.deadline=time.monotonic()+args.max_minutes*60
    try:
        if args.command=='inspect':
            b.grab();print(json.dumps(b.enhance_state() if b.page()=='enhance' else {'page':b.page()},ensure_ascii=False,indent=2));return
        b.run_batch()
    except Stop:
        b.save_checkpoint('stopped');b.event('stopped',heroes=len(b.visited),upgrades=b.upgrades,gold_spent=b.spent,reason=b.stop_reason)
    except Exception as e:
        b.save_checkpoint('error');b.snap('error');b.event('error',message=str(e));raise

if __name__=='__main__':main()
