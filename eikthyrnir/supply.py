"""4F zero-material handling and bounded 1–3F refill. Never buy resources."""
import datetime
import json
from functools import lru_cache
from pathlib import Path
import time
import numpy as np
from PIL import Image
from pybattle.core import Stop,compare,adb
from eikthyrnir.farm.vision import read_quantity


class SupplyNeeded(Exception):pass


@lru_cache(maxsize=1)
def templates():
    folder=Path(__file__).parent/'farm/anchors'
    return {n:np.asarray(Image.open(folder/(n+'.png')).convert('RGB'),dtype=np.float32)
            for n in ('river_unlock','normal_tab')}


def matches(scr,name):
    x,y,w,h={'river_unlock':(240,965,600,90),'normal_tab':(250,435,280,75)}[name]
    score,mad=compare(scr[y:y+h,x:x+w],templates()[name])
    return score>=.84 and mad<=35


class SupplyMixin:
    MAX_SUPPLY_CYCLES=20

    def supply_event(self,kind,**extra):
        row={'t':datetime.datetime.now().astimezone().isoformat(),'event':kind,**extra}
        with (Path(self.here)/'supply_events.jsonl').open('a',encoding='utf-8') as stream:
            stream.write(json.dumps(row,ensure_ascii=False)+'\n')

    def tap(self,x,y,why=''):
        # Correct the old shared log label, without changing other bosses.
        return super().tap(x,y,why.replace('황혼의 근원','강물의 근원'))

    def grab(self):
        super().grab()
        if getattr(self,'freeze_mode',None)!='enter':return self.scr
        if not matches(self.scr,'river_unlock'):return self.scr
        if not matches(self.scr,'normal_tab'):raise Stop('강물의 근원 Normal 탭 확인 실패')
        first=read_quantity(self.scr);proof=self.snap('river_quantity')
        time.sleep(.4);super().grab()
        second=read_quantity(self.scr) if matches(self.scr,'river_unlock') else None
        self.supply_event('inventory_read',quantity=second,screenshot=proof)
        if first is None or first!=second:
            raise Stop('강물의 근원 수량 미확인 → 구매/추정 없이 정지')
        if second>0:return self.scr
        self.tap(365,1290,'강물의 근원 0 → 잠금 해제 취소');time.sleep(1);super().grab()
        if not self.has_any(['stage_list']):raise Stop('수급 전 층 목록 복귀 실패')
        raise SupplyNeeded()

    def enter(self,timeout=120):
        while True:
            try:
                self.prepare_four()
                entered=super().enter(timeout)
                if entered:self.ensure_manual()
                return entered
            except SupplyNeeded:
                cycles=getattr(self,'supply_cycles',0)
                if cycles>=self.MAX_SUPPLY_CYCLES:
                    raise Stop('이번 실행 수급 20바퀴 한도')
                self.supply_cycles=cycles+1
                self.log('  강물의 근원 부족 → 1~3층 수급 %d/%d'%(self.supply_cycles,self.MAX_SUPPLY_CYCLES))
                self.supply_event('refill_started',cycle=self.supply_cycles)
                from eikthyrnir.farm.bot import Farm
                farmer=Farm(Path(self.here)/'farm',owner=self)
                gain=farmer.run_cycle()
                farmer.reset_progress()
                from eikthyrnir.farm.team import Team
                Team(farmer).four()
                self.four_ready=True
                adb('shell','input','swipe','900','650','900','1450','500')
                time.sleep(1)
                self.supply_event('refill_finished',cycle=self.supply_cycles,observed_river_gain=gain)
                self.log('  1~3층 수급 완료 → 재고를 다시 읽고 4층 복귀')
                # Supply stages do not add a 4F attempt/result/loss.
            except Stop as error:
                if str(error):self.log('  수급/복귀 정지: '+str(error))
                raise

    def prepare_four(self):
        if getattr(self,'four_ready',False):return
        from eikthyrnir.farm.team import Team
        super().grab()
        if self.phase():return
        team=Team(self)
        if not team.is_overview():
            from eikthyrnir.farm.bot import Farm
            farmer=Farm(Path(self.here)/'farm',owner=self)
            farmer.reset_progress()
        team.four()
        if self.has_any(['start_btn']):
            self.back('4층 선택 전 목록');time.sleep(1);super().grab()
        adb('shell','input','swipe','900','650','900','1450','500');time.sleep(1)
        self.four_ready=True

    def ensure_manual(self):
        from eikthyrnir.farm.vision import auto_enabled
        from eikthyrnir.farm.team import reference, fixed
        # 4F locks AUTO in the observed client. Verify the lock or an actual
        # AUTO control before any manual cards. Never tap the locked control.
        for _ in range(3):
            super().grab()
            if fixed(self.scr,'auto_locked',(790,15,90,90)):return
            n,m=compare(self.scr[42:75,792:874],reference('auto_button'))
            if n<.85 or m>30:raise Stop('4층 AUTO 표시 미확인')
            if not auto_enabled(self.scr):return
            self.tap(834,56,'수급 후 4층 수동 전투로 복원');time.sleep(1)
        raise Stop('4층 AUTO 꺼짐 확인 실패')
