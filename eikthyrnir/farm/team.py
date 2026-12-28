"""Restore the observed farming formation or user-approved recommended team #2."""
from functools import lru_cache
from pathlib import Path
import time
import numpy as np
from PIL import Image
from pybattle.core import Stop, adb, compare

ROOT=Path(__file__).parent

@lru_cache(maxsize=24)
def reference(name):return np.asarray(Image.open(ROOT/'teams'/(name+'.png')).convert('RGB'),dtype=float)

def fixed(scr,name,box,threshold=.90):
    x,y,w,h=box;n,m=compare(scr[y:y+h,x:x+w],reference(name))
    return n>=threshold and m<25

def find_hero(scr,name):
    """Exact face art; ranking, equipped badges and scrolling do not affect it."""
    image=Image.fromarray(scr.astype(np.uint8));ref=reference(name)
    a=np.asarray(image.crop((40,1030,1040,1730)).resize((250,175)),dtype=float).mean(2)
    t=np.asarray(Image.fromarray(ref.astype(np.uint8)).resize((25,20)),dtype=float).mean(2);t-=t.mean()
    p=np.lib.stride_tricks.sliding_window_view(a,t.shape);d=p-p.mean((-2,-1),keepdims=True)
    scores=(d*t).sum((-2,-1))/(np.sqrt((d*d).sum((-2,-1))*(t*t).sum())+1e-6)
    y,x=np.unravel_index(np.argmax(scores),scores.shape)
    best=(-1,None,None,None)
    for dy in range(-4,5):
        for dx in range(-4,5):
            xx,yy=40+int(x)*4+dx,1030+int(y)*4+dy
            tile=np.asarray(image.crop((xx,yy,xx+100,yy+80)),dtype=float)
            n,m=compare(tile,ref)
            if n>best[0]:best=(n,m,xx+50,yy+30)
    return best[2:] if best[0]>=.94 and best[1]<15 else None

class Team:
    def __init__(self,bot):self.bot=bot
    def read(self):
        self.bot.check_stop();self.bot.grab();return self.bot.scr
    def tap(self,x,y,why):
        self.bot.tap(x,y,why);time.sleep(1.5);return self.read()
    def is_overview(self):return fixed(self.bot.scr,'overview',(330,250,420,80))
    def open(self):
        self.read()
        if self.bot.has_any(['start_btn']):
            self.bot.back('팀 전환 전 층 목록');time.sleep(1);self.read()
        if self.bot.has_any(['stage_list']):self.tap(540,1850,'파티 편성 열기')
        if not self.is_overview():raise Stop('파티 편성 화면 미확인(진행 정보 초기화 필요)')
    def choose(self,slot,name,link=False):
        # Clicking a different upper slot resets the inventory scroll position.
        self.tap(([225,475,720,965] if link else [170,420,665,910])[slot],980 if link else 780,'수급 %s %d 선택'%('인연' if link else '영웅',slot+1))
        if not fixed(self.bot.scr,'editor_ok',(400,1785,280,70)):
            raise Stop('영웅 선택 화면 미확인')
        hit=None
        for page in range(32):
            hit=find_hero(self.bot.scr,name)
            if hit:break
            adb('shell','input','swipe','1000','1600','1000','1250','1000')
            time.sleep(.8);self.read()
        if not hit:raise Stop('수급 영웅/인연을 찾지 못함: '+name)
        self.tap(*hit,'확인한 초상화 '+name)
        if not fixed(self.bot.scr,'equip',(405,1780,270,70)):
            raise Stop('편성 버튼 미확인: '+name)
        self.tap(540,1810,'선택한 영웅/인연 편성')
        # Duplicate-main warnings mean the wrong hero/slot; never confirm them.
        if not fixed(self.bot.scr,'editor_ok',(400,1785,280,70)):
            self.bot.snap('team_equip_unknown');raise Stop('편성 결과 미확인: '+name)
        self.tap(540,1820,'영웅 선택 완료')
        if not self.is_overview():raise Stop('편성 완료 뒤 화면 미확인')
    def farm(self):
        self.open()
        if not fixed(self.bot.scr,'farm_overview',(115,590,850,435)):
            for slot,name in enumerate(('mael_escanor','meli_lr','meli_other','ban')):self.choose(slot,name)
            for slot,name in ((3,'link4'),(0,'roxy'),(1,'mael'),(2,'rimuru')):self.choose(slot,name,True)
        self.read()
        if not fixed(self.bot.scr,'farm_overview',(115,590,850,435)):
            self.bot.snap('farm_restore_mismatch');raise Stop('수급팀/인연 복원 검증 실패')
        self.bot.snap('farm_team_restored')
        self.tap(540,1610,'수급팀 등록')
        if not self.bot.has_any(['stage_list','start_btn']):raise Stop('수급팀 등록 뒤 화면 미확인')
    def four(self):
        self.open()
        if not fixed(self.bot.scr,'four_overview',(115,590,850,435)):
            self.tap(195,1345,'사용자 지정 추천팀 열기')
            if not fixed(self.bot.scr,'recommend2',(250,660,465,200)):
                raise Stop('추천팀 2번의 티르·프레이·토르·스쿨드 확인 실패')
            self.tap(850,765,'사용자 지정 추천팀 2번')
            if not fixed(self.bot.scr,'recommend_confirm',(250,230,580,55)):
                raise Stop('추천팀 적용 확인창 미확인')
            self.tap(710,1685,'추천팀 2번 적용')
            # The applied-team toast temporarily covers the middle portraits.
            for _ in range(4):
                if fixed(self.bot.scr,'four_overview',(115,590,850,435)):break
                time.sleep(1);self.read()
        if not fixed(self.bot.scr,'four_overview',(115,590,850,435)):
            self.bot.snap('four_restore_mismatch');raise Stop('4층 추천팀 복원 검증 실패')
        self.bot.snap('four_team_restored')
        self.tap(540,1610,'4층 추천팀 등록')
        if not self.bot.has_any(['stage_list','start_btn']):raise Stop('4층팀 등록 뒤 화면 미확인')
