#!/usr/bin/env python3
"""Registered 1–3F team, bounded farming; preserve AUTO and team settings."""
import datetime
import json
from pathlib import Path
import sys
import time
import uuid
import numpy as np
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from pybattle.core import Bot, Stop, adb
from pybattle.rewards import record as record_rewards, default_reader
from eikthyrnir.recovery import FreezeRecoveryMixin, HostResumed, keep_awake
from eikthyrnir.farm.vision import auto_enabled, party_floor, river_drop, floor_position

HERE=Path(__file__).resolve().parent



class Farm(FreezeRecoveryMixin,Bot):
    NAME='에이크 1~3층 수급'
    LOOSE={'sleep':.6,'victory':.6,'phase1':.7,'phase2':.7,'phase3':.7,'phase4':.7}
    LOOSE_MAD={'sleep':70,'victory':60,'phase1':45,'phase2':45,'phase3':45,'phase4':45}
    STATIC_MENUS=FreezeRecoveryMixin.STATIC_MENUS+('first_reward',)
    START=(552,1830); RESULT_OK=(540,1800)
    POTION_USE=(541,1448);POTION_CLOSE=(891,590)

    def __init__(self,here=HERE,owner=None):
        self.owner=owner;self.floor=1;self.first_reward=None;self.attempt=None
        super().__init__(str(here))
        if owner:
            self.stop_path=owner.stop_path
            self.max_potions=max(0,owner.max_potions-owner.potions)
        self.river_reference=Image.open(Path(self.here)/'anchors/river_tile.png').convert('RGB')

    def load(self):
        super().load()
        common=Bot(str(Path(self.here).parent))
        for name in ('stage_list','start_btn','victory','defeat','skip','sleep','potion_pop','potion_pop2',
                     'need_move','phase1','phase2','phase3','phase4','pause_return','pause_quit'):
            if name in common.tpl:
                self.anchors[name]=common.anchors[name];self.tpl[name]=common.tpl[name]

    def event(self,kind,**extra):
        row={'t':datetime.datetime.now().astimezone().isoformat(),'event':kind,'floor':self.floor,
             'attempt':self.attempt,**extra}
        with (Path(self.here)/'supply_events.jsonl').open('a',encoding='utf-8') as stream:
            stream.write(json.dumps(row,ensure_ascii=False)+'\n')

    def capture_first(self):
        if self.first_reward is not None:return
        proof=self.snap('floor%d_first_reward'%self.floor)
        drop=river_drop(self.scr,self.river_reference)
        self.first_reward={'screenshot':proof,'drop':drop}
        self.event('first_reward',**self.first_reward)
        # Separate event from ordinary loot. The target is verified; other popup
        # items are not guessed. Existing reports can aggregate the verified item.
        row={'version':1,'attempt':self.attempt+':first','t':datetime.datetime.now().astimezone().isoformat(),
             'boss':'eikthyrnir','floor':self.floor,'result':'win','status':'review','part':'first_clear',
             'reason':'강물의 근원 확인; 첫 보상창의 다른 아이템은 원본 참고','gold':0,
             'screenshot':str(Path(proof).relative_to(self.here)),
             'items':([{'id':'river_root','name':'강물의 근원','quantity':drop['quantity'],
                        'source':'guaranteed','confidence':drop['confidence'],'box':drop['box']}]
                      if drop and drop['quantity'] is not None else [])}
        with (Path(self.here)/'rewards.jsonl').open('a',encoding='utf-8') as stream:
            stream.write(json.dumps(row,ensure_ascii=False)+'\n')
        self.log('  %d층 첫 보상: 강물의 근원 %s'%(self.floor,drop['quantity'] if drop else '미확인'))

    def grab(self):
        super().grab()
        if self.attempt and self.has_any(['first_reward']):
            self.capture_first()
            self.tap(900,1300,'기록한 첫 클리어 보상 닫기')
            time.sleep(1);super().grab()
        return self.scr

    def navigate(self,floor):
        self.floor=floor
        for _ in range(4):
            self.grab()
            if self.has_any(['stage_list']):return
            if self.has_any(['sleep']):self.tap(540,960,'절전 해제')
            elif self.has_any(['start_btn']):self.back('층 목록으로 복귀')
            elif self.has_any(['victory','defeat']):
                raise Stop('이전 결과를 먼저 기록해야 합니다')
            else:raise Stop('수급 시작 화면 미확인')
            time.sleep(1)
        raise Stop('층 목록 복귀 실패')

    def reset_progress(self):
        self.navigate(1)
        if self.has_any(['reset_button']):
            self.tap(540,1850,'1~3층 수급 반복 초기화')
            time.sleep(1);self.grab()
            if not self.has_any(['reset_prompt']):raise Stop('초기화 확인 문구 불일치')
            self.tap(710,1100,'확인한 수급 진행 정보 초기화')
            time.sleep(1);self.grab()
            if not self.has_any(['stage_list']):raise Stop('초기화 뒤 층 목록 미확인')

    def enter_floor(self,floor):
        self.navigate(floor)
        if floor==1:
            self.reset_progress()
            from eikthyrnir.farm.team import Team
            Team(self).farm()
            self.navigate(floor)
        adb('shell','input','swipe','900','1400','900','650','500')
        time.sleep(1);self.grab()
        hit=floor_position(self.scr,floor)
        if not hit:raise Stop('수급 대상 층을 찾지 못함')
        self.tap(*hit,'%d층 선택'%floor)
        time.sleep(1.5);self.grab()
        # Party title and all four portrait references are checked before stamina.
        if not self.has_any(['start_btn']) or not self.has_any(['farm_team']) or not self.has_any(['sun_selected']):
            self.snap('wrong_farm_team');raise Stop('등록한 수급팀/시작 화면 불일치')
        if party_floor(self.scr)!=floor:raise Stop('선택한 층 제목 불일치')
        self.floor=floor
        return super().enter()

    def auto_on(self):return auto_enabled(self.scr)

    def battle(self,timeout=1200):
        self.mem={};self.turn_no=0;self.bad=set();self.freeze_active=True
        started=time.monotonic();off_since=None;auto_taps=0
        try:
            while time.monotonic()-started<timeout:
                self.freeze_mode='turn'
                try:self.grab()
                except HostResumed:
                    started=time.monotonic();off_since=None;continue
                except Exception as error:
                    from eikthyrnir.recovery import ScreenRecovered
                    if isinstance(error,ScreenRecovered):off_since=None;continue
                    raise
                self.freeze_mode=None
                result=self.result_screen()
                if result:return result
                if self.has_any(['sleep']):self.tap(540,960,'절전 해제');time.sleep(1);continue
                if self.phase() and self.has_any(['auto_button']):
                    if self.auto_on():off_since=None
                    elif off_since is None:off_since=time.monotonic()
                    elif time.monotonic()-off_since>=6:
                        if auto_taps>=2:raise Stop('1~3층 AUTO 켜짐 확인 실패')
                        self.tap(834,56,'사용자 승인: 1~3층 AUTO 켜기')
                        auto_taps+=1;off_since=None;time.sleep(1)
                else:off_since=None
                self.check_ar();time.sleep(.8)
            self.snap('farm_battle_timeout');return 'stuck'
        finally:self.freeze_active=False;self.freeze_mode=None

    def capture_rewards(self,result):
        self._reward=None
        if result=='win':
            deadline=time.monotonic()+20;previous=None
            reader=default_reader()
            while time.monotonic()<deadline:
                self.check_stop();self.grab();image=Image.fromarray(self.scr.astype(np.uint8))
                positions=reader.positions(image) if reader.ready(image) else []
                if positions and positions==previous:break
                previous=positions;time.sleep(.8)
        image=Image.fromarray(self.scr.astype(np.uint8))
        self._reward=record_rewards(self.here,image,'eikthyrnir',self.floor,result,self.attempt)
        self._reward_attempt=self.attempt

    def record(self,result):
        path=Path(self.here)/'results.json'
        rows=json.loads(path.read_text()) if path.exists() else []
        rows.append({'t':datetime.datetime.now().isoformat(timespec='seconds'),'floor':self.floor,
                     'r':result,'attempt':self.attempt,'first_reward':self.first_reward,
                     'reward_attempt':self._reward['attempt'] if self._reward else None})
        temporary=path.with_suffix('.tmp');temporary.write_text(json.dumps(rows,ensure_ascii=False,indent=2));temporary.replace(path)

    def run_cycle(self,resume_floor=None,first_proof=None,start_floor=1):
        start=resume_floor or start_floor
        gained=0
        try:
            for floor in range(start,4):
                streak=0
                # The persisted same-floor loss streak is carried across starts.
                path=Path(self.here)/'results.json'
                if path.exists():
                    for row in reversed(json.loads(path.read_text())):
                        if row['floor']!=floor:continue
                        if row['r']=='win':break
                        streak+=1
                        if streak>=3:break
                if streak>=3:raise Stop('%d층 기존 3연패'%floor)
                while streak<3:
                    self.floor=floor;self.attempt=uuid.uuid4().hex;self.first_reward=None;self._reward=None
                    if floor==resume_floor:
                        self.grab()
                        if first_proof:
                            saved=self.scr;self.scr=np.asarray(Image.open(first_proof).convert('RGB'),dtype=np.float32)
                            self.capture_first();self.scr=saved
                        resume_floor=None
                    elif not self.enter_floor(floor):raise Stop('수급 입장 실패')
                    self.event('floor_started')
                    result=self.result_screen() or self.battle()
                    self.snap('floor%d_%s'%(floor,result));self.capture_rewards(result);self.record(result)
                    self.event('floor_result',result=result)
                    if self._reward:
                        gained+=sum(item['quantity'] for item in self._reward.get('items',[])
                                    if item.get('id')=='river_root' and isinstance(item.get('quantity'),int))
                    if self.first_reward and self.first_reward['drop']:
                        gained+=self.first_reward['drop']['quantity'] or 0
                    if result=='stuck':raise Stop('수급 전투 진행 불가')
                    if not self.after():raise Stop('수급 결과 복귀 실패')
                    if result=='win':break
                    streak+=1
                if streak>=3:raise Stop('%d층 3연패'%floor)
            self.event('cycle_complete',observed_river_gain=gained)
            return gained
        finally:
            if self.owner:self.owner.potions+=self.potions


def main():
    import argparse
    p=argparse.ArgumentParser();p.add_argument('command',choices=['run','now']);p.add_argument('cycles',type=int,nargs='?',default=1)
    p.add_argument('--resume-floor',type=int,choices=(1,2,3));p.add_argument('--first-proof');p.add_argument('--start-floor',type=int,choices=(1,2,3),default=1)
    args=p.parse_args();bot=Farm()
    if args.command=='now':bot.grab();print(bot.describe());return
    if not 1<=args.cycles<=5:p.error('한 번에 1~5회 수급만 허용')
    try:
        with keep_awake():
            for index in range(args.cycles):
                bot.log('수급 한 바퀴 %d/%d'%(index+1,args.cycles))
                bot.run_cycle(args.resume_floor if index==0 else None,args.first_proof if index==0 else None,args.start_floor if index==0 else 1)
    except Stop as error:bot.log('수급 정지: %s'%error)

if __name__=='__main__':main()
