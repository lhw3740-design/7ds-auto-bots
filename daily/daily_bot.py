#!/usr/bin/env python3
"""일일 퀘스트 봇 — 사용자가 2026-12-09에 직접 진행한 순서(daily/rec/0209_1)를 그대로 따라 한다(상점 방문 제외).

순서: 매출 정산 → AD BONUS 무료 룰렛 5회 → 기사단 출석 → SP던전 요새 첨탑 사라스 소탕(MAX)
      → 순찰대 보상·자동 편성·역참 타라 파견 → 소환전 소탕 → 섬멸전 Hell 6종(AI 초대: 검색 메뉴의 추천 AI 첫 줄)
      → 친구 우정 코인 모두 보내기 → 일일 임무 화면 열어서 확인.
규칙: 다이아 사용 금지, 구매는 할인 식재료 7종만 허용, 섬멸전에서 지면 그 보스는 건너뜀.
오늘 끝낸 작업은 state/<날짜>.json에 적어 두고 다시 돌려도 건너뛴다(--force로 무시). 게임 일일 초기화 = 자정.

사용:
  python3 daily_bot.py run [--only sales,adbonus,guild,sarasu,patrol,annihil,friends,mission] [--force]
  python3 daily_bot.py detect          # 지금 화면에서 보이는 앵커
  python3 daily_bot.py test x.png      # 저장된 화면으로 같은 판정
  python3 daily_bot.py mkanchors rec/0209_1
멈추기: Ctrl+C 또는 daily/stop 파일 만들기(touch stop).
"""
import os, sys, time, json, struct, subprocess, datetime
import numpy as np
from PIL import Image
import vision
import village_shop

HERE = os.path.dirname(os.path.abspath(__file__))
ADB = os.environ.get("RB_ADB", "/Applications/BlueStacks.app/Contents/MacOS/hd-adb")
SERIAL = os.environ.get("RB_SERIAL", "127.0.0.1:5555")
LOG = os.path.join(HERE, "log.txt")
FRAMES = os.path.join(HERE, "frames")
STATE_DIR = os.path.join(HERE, "state")
STOP = os.path.join(HERE, "stop")

# adbonus: 12-10부터 AD BONUS 아이콘이 뽑기 화면(다이아 뽑기 버튼)으로 연결 → 사용자 요청으로 기본 순서에서 뺌(--only adbonus로만)
TASKS = ["sales", "ale", "guild", "gacha", "sarasu", "patrol", "annihil", "ingredients", "friends", "mission"]
# 섬멸전 보스: 사용자가 한 순서, 섬멸전 화면에서 카드 위치
BOSSES = [("인듀라", 887, 1250), ("원초의마신", 553, 1250), ("벨모스", 187, 1250),
          ("하우렉스", 887, 700), ("회색마신", 553, 700), ("붉은마신", 203, 700)]
# 난이도: 기본 Hell. 인듀라는 Hell이 어려워(12-10 AI와 36턴 넘게 끌다 실패) 가장 낮은 Extreme으로(사용자 결정 12-10)
DIFF = {"인듀라": "extreme"}
NAV = {"주점": (105, 1810), "퀘스트": (285, 1810), "메뉴": (960, 1810)}


class Stop(Exception): pass


def log(msg):
    line = datetime.datetime.now().strftime("%m-%d %H:%M:%S") + "  " + msg
    print(line, flush=True)
    with open(LOG, "a", encoding="utf-8") as f: f.write(line + "\n")


def adb(*args, timeout=15, binary=False):
    r = subprocess.run([ADB, "-s", SERIAL] + list(args), capture_output=True, timeout=timeout)
    return r.stdout if binary else r.stdout.decode("utf-8", "replace")


class Bot:
    def __init__(self, force=False, dry=False):
        self.v = vision.Vision()
        self.force = force
        self.dry = dry   # 시험용: 소모하는 버튼(소탕 시작·섬멸전 진행) 직전에 취소하고 돌아온다
        os.makedirs(FRAMES, exist_ok=True); os.makedirs(STATE_DIR, exist_ok=True)
        self.state_path = os.path.join(STATE_DIR, datetime.date.today().isoformat() + ".json")
        self.state = json.load(open(self.state_path)) if os.path.exists(self.state_path) else {}
        self.last_ar = 0
        self.scr = None

    # ---------- 기기 ----------
    def grab(self):
        for _ in range(3):
            raw = adb("exec-out", "screencap", binary=True)
            if len(raw) > 16:
                w, h = struct.unpack("<II", raw[:8]); hdr = len(raw) - w * h * 4
                if hdr in (12, 16) and (w, h) == (1080, 1920):
                    self.scr = np.frombuffer(raw[hdr:], np.uint8).reshape(h, w, 4)[:, :, :3].astype(np.float32)
                    return self.scr
            subprocess.run([ADB, "connect", SERIAL], capture_output=True); time.sleep(1.5)
        raise RuntimeError("screencap 실패 (BlueStacks/ADB 확인, 해상도 1080x1920 세로)")

    def tap(self, x, y, why=""):
        self.check_stop()
        adb("shell", "input", "tap", str(x), str(y))
        if why: log("  tap %d,%d  %s" % (x, y, why))

    def swipe(self, x1, y1, x2, y2, ms=500):
        adb("shell", "input", "swipe", str(x1), str(y1), str(x2), str(y2), str(ms))

    def snap(self, name):
        p = os.path.join(FRAMES, datetime.datetime.now().strftime("%H%M%S_") + name + ".png")
        if self.scr is not None: Image.fromarray(self.scr.astype(np.uint8)).save(p)
        return p

    def check_stop(self):
        if os.path.exists(STOP): raise Stop()

    def check_ar(self):
        """전투 입장 때 뜨는 AR 설치 안내 창(게임 안 InstallActivity) → 뒤로가기"""
        if time.time() - self.last_ar < 2: return   # 12-14: 스토어로 넘어간 뒤 4초 만에 게임이 죽어서 5초 → 2초
        self.last_ar = time.time()
        acts = adb("shell", "dumpsys activity activities | grep -E 'topResumedActivity|mResumedActivity'")
        # 12-11: 플레이 스토어가 켜져 있으면 스토어의 'Google Play Services for AR' 페이지(com.android.vending)로 넘어감 → 그것도 닫기
        if "com.google.ar.core.InstallActivity" in acts or "com.android.vending/" in acts:
            adb("shell", "input", "keyevent", "4"); log("  AR 설치 안내 창 닫음")

    # ---------- 인식 ----------
    # 전투 화면 표시(battle)는 왼쪽 위 'Phase N' 글자라 페이즈 숫자가 바뀌면 0.75 정도로 떨어진다(12-10 인듀라 3페이즈).
    # 전투가 아닌 화면은 0.12 이하라 기준을 낮춤.
    LOOSE = {"battle": 0.65, "sleep": 0.6}

    # 12-13: SP던전 제목 뒤 성 배경이 바뀌어(어두운 쪽으로 이동) 글자는 같아도 색 차이 39 > 32 → 사라스가 '목록 안 열림'으로 실패.
    # 제목 글자 NCC는 0.88로 충분하고 다른 화면은 0.3 이하라 색 기준만 넓힘.
    # 12-14: 돌림판 위에 뜬 절전 화면은 배경이 어두워 sleep이 0.72/40으로 안 잡혀 계속 멈춰 있었음(다른 화면 최고 0.32).
    LOOSE_MAD = {"sp_list": 70, "sleep": 70}

    def has(self, name, scr=None):
        return self.v.has(self.scr if scr is None else scr, name, ncc=self.LOOSE.get(name, vision.NCC_MIN),
                          mad=self.LOOSE_MAD.get(name, vision.MAD_MAX))

    def auto_on(self):
        a = self.scr[0:120, 866:986]
        yy, xx = np.mgrid[0:120, 0:120]; r = np.hypot(xx - 60, yy - 60); ring = (r > 36) & (r < 58)
        y = (a[..., 0] > 200) & (a[..., 1] > 150) & (a[..., 2] < 90) & ring
        return int(y.sum()) > 150

    def roulette(self):
        """SP 던전 AD BONUS 돌림판(사라스 소탕 뒤 뜸, '1일 5회 무료'). 사용자 요청 12-11: 닫지 말고 아래 초록 AD FREE 버튼으로
        5번 돌려 보상 받기. 무료 회수가 끝나면(초록 버튼 대신 광고 버튼) 닫는다. 다이아 버튼은 누르지 않음."""
        spins = self.state.get("roulette", 0); t0 = time.time()
        log("  AD BONUS 돌림판 (오늘 %d회 돌림)" % spins)
        idle = None; backs = 0
        while time.time() - t0 < 300:
            self.check_stop(); self.grab()
            if self.has("sleep"): self.tap(600, 700, "절전 모드 해제"); time.sleep(1.5); continue
            if self.has("reward_ad"): self.tap(700, 1630, "보상 받기")
            elif self.has("skip"): self.tap(540, 1606, "SKIP")
            elif self.has("adfree") and spins < 5:
                spins += 1; self.done("roulette", spins); self.tap(540, 1640, "돌림판 무료 %d/5" % spins); backs = 0
            elif self.has("adfree") or self.has("ad_close"):
                self.tap(960, 135, "돌림판 닫기(%d회 끝)" % spins); time.sleep(1.5); return True
            else:
                # 12-14: SKIP 뒤 돌림판이 멈추고 가운데 보상만 보이는 화면(버튼 없음, frames/005300_wheel_stopped.png)에서
                # 아무것도 안 눌러 그대로 멈춤 → 절전 모드까지 감. 12-12엔 뒤로가기 키로 다음 회차(AD FREE 버튼)로 넘어갔음 → 4초 지나면 뒤로가기.
                self.check_ar()
                if idle is None: idle = time.time()
                elif time.time() - idle > 4:
                    if backs >= 3: return True   # 뒤로가기를 눌러도 돌림판이 안 보이면 끝난 것으로 봄
                    backs += 1; adb("shell", "input", "keyevent", "4"); log("  돌림판 결과 → 뒤로가기 키(%d)" % backs); idle = None
                time.sleep(1.3); continue
            idle = None
            time.sleep(1.3)
        return True

    def dismiss(self):
        """어느 작업 중이든 나오면 넘겨야 하는 화면들. 눌렀으면 True"""
        if self.has("adfree") or self.has("reward_ad") or (self.has("skip") and self.has("ad_close")): return self.roulette()
        if self.has("sleep"): self.tap(600, 700, "절전 모드 해제"); return True
        # 12-14: 섬멸전 입장 때 AR 안내 → 플레이 스토어 페이지로 넘어간 4초 사이 안드로이드가 백그라운드 게임을
        # 'excessive cpu'(phantom 프로세스)로 죽여 타이틀로 돌아감 → 타이틀 탭 → 로그인 공지 창들은 X(1030,128)만 누름.
        # 타이틀에서 뒤로가기를 누르면 '종료할게요/좀더 할래요' 창 → 좀더 할래요.
        if self.has("retry_pop"): self.tap(370, 1124, "섬멸전 다시 도전? → 취소"); return True
        if self.has("quit_pop"): self.tap(760, 1274, "게임 종료 창 → 좀더 할래요"); return True
        if self.has("title"): self.tap(540, 1640, "타이틀 화면(게임이 다시 켜짐) → 시작"); time.sleep(10); return True
        if self.has("notice_x"): self.tap(1030, 128, "공지 창 X"); return True
        # 12-12: 아이템 창고 가득 → '다이아로 창고 확장' 창. 초록(다이아) 버튼은 절대 안 누르고 X로 닫음
        if self.has("inv_full"): self.inv_full = True; self.tap(860, 675, "창고 가득 창 X(다이아 안 씀)"); return True
        # 12-11: 다른 사람의 '이벤트 협동전 초대' 창이 아무 때나 뜸 → 나중에 보기(수락 안 함)
        if self.has("invite_pop"): self.tap(368, 1560, "협동전 초대 → 나중에 보기"); return True
        if self.has("daily_done"): self.tap(540, 1500, "일일 임무 완료 팝업"); return True
        # RESULT·QUEST INFO는 빈 곳(녹화에서 사용자가 누른 자리)을 누른다.
        # (540,1500)은 RESULT의 영웅 카드 자리라 사라스 소탕 뒤 다른 화면으로 빠졌음(12-10)
        # 12-12: 퀘스트 줄이 2개(소환전 클리어+행동력 소모)면 박스가 y 780~1340까지 내려와 (820,1200)이 박스 안이라 안 닫혀 무한 반복
        # → 박스 아래 빈 곳(900,1420, 실기 확인). 그래도 계속 보이면 다른 빈 곳을 돌아가며 누른다.
        if self.has("quest_info"):
            self.qi_n = getattr(self, "qi_n", 0) + 1
            pts = [(900, 1420), (900, 1420), (950, 250), (540, 1880), (820, 1200)]
            x, y = pts[(self.qi_n - 1) % len(pts)]
            self.tap(x, y, "QUEST INFO"); return True
        if self.has("result"): self.tap(820, 1160, "RESULT"); return True
        if self.has("reward_pop"): self.tap(367, 1610, "REWARD 알림 닫기"); return True  # 순찰 보상 획득 뒤(12-10)
        if self.has("majin"): self.tap(540, 1500, "마신침공"); return True
        if self.has("enemy_info"): self.tap(621, 1676, "적 정보 확인"); return True
        return False

    def wait(self, names, timeout=10, dismiss=True, every=0.8):
        """names 중 하나가 보일 때까지. 보이면 그 이름, 시간 넘으면 None"""
        t0 = time.time()
        while time.time() - t0 < timeout:
            self.check_stop(); self.grab()
            for n in names:
                if self.has(n): return n
            if self.has("sleep"): self.tap(600, 700, "절전 모드 해제"); time.sleep(1.5); continue
            if dismiss and self.dismiss(): time.sleep(1.2); continue
            self.check_ar()
            time.sleep(every)
        return None

    def is_main(self):
        return self.has("main_eye") and not self.has("sidemenu")

    def go_main(self):
        for i in range(20):
            self.grab()
            if self.is_main(): return True
            if self.dismiss(): time.sleep(1.5); continue
            if self.has("sidemenu"): self.tap(105, 1605, "사이드 메뉴 닫기")
            elif self.has("ad_close"): self.roulette()
            elif self.has("guildwar"): self.tap(1001, 240, "대항전 창 닫기")
            elif self.has("back"): self.tap(70, 65, "뒤로")
            # 12-11: 전투 중 뒤로가기 = '정말 전투를 포기하겠습니까?' 창 → 전투 중이면 누르지 않고 전투를 끝까지 진행
            elif self.has("battle") or self.has("surrender"):
                if self.has("surrender"): self.tap(380, 1148, "포기 창 취소")
                else: log("  전투 중 → 전투 계속"); self.fight("(진행 중)")
            else: adb("shell", "input", "keyevent", "4"); log("  뒤로가기 키")
            time.sleep(2)
        self.snap("no_main"); log("주점 화면으로 못 돌아옴 → 중단")
        raise Stop()

    def done(self, key, val=True):
        self.state[key] = val
        tmp = self.state_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.state, f, ensure_ascii=False, indent=1)
        os.replace(tmp, self.state_path)

    # ---------- 작업 ----------
    def t_sales(self):
        self.go_main()
        self.tap(95, 1590, "사이드 메뉴")
        if not self.wait(["sidemenu"], 5): log("  사이드 메뉴 안 열림"); return False
        self.tap(110, 1444, "매출 정산"); time.sleep(2.5)
        self.go_main()
        return True

    def t_adbonus(self):
        self.go_main()
        # 무료 5회를 다 쓰면 아이콘이 사라지고 그 자리에 다른 아이콘(YEARPASS 등)이 올라온다 → 찾아서만 누름
        hit = self.v.find_x(self.scr, "ad_icon", 250, 1350, ncc=0.8, x0=0, x1=260)
        if not hit: log("  AD BONUS 아이콘 없음 → 오늘 무료 다 씀"); return True
        self.tap(hit[0], hit[1], "AD BONUS (ncc %.2f)" % hit[2])
        if not self.wait(["adfree", "ad_close", "skip", "reward_ad"], 8, dismiss=False):
            self.snap("adbonus_open"); log("  AD BONUS 화면 안 열림"); return False
        spins = 0; t0 = time.time()
        while time.time() - t0 < 240:
            self.check_stop(); self.grab()
            if self.has("reward_ad"): self.tap(700, 1630, "보상 받기")
            elif self.has("skip"): self.tap(540, 1606, "SKIP")
            elif self.has("adfree"):
                if spins >= 5: self.tap(960, 135, "무료 5회 끝 → 닫기")
                else: spins += 1; self.tap(540, 1640, "무료 룰렛 %d" % spins)
            elif self.has("ad_close"): self.tap(960, 135, "무료 없음 → 닫기")
            elif self.is_main(): break
            time.sleep(1.3)
        log("  AD BONUS 무료 %d회" % spins)
        self.go_main()
        return True

    def t_guild(self):
        for i in range(2):   # 12-11: 첫 탭이 안 먹힘 → 한 번 더
            self.go_main()
            self.tap(838, 1318, "기사단")
            n = self.wait(["guildwar", "guild_info"], 8)
            if n: break
        if n == "guildwar":
            self.tap(1001, 240, "대항전 창 닫기"); n = self.wait(["guild_info"], 6)
        if n != "guild_info": self.snap("guild"); log("  기사단 화면 안 열림"); return False
        self.tap(200, 1638, "출석")
        if self.wait(["reward_guild"], 5, dismiss=False): self.tap(540, 1300, "출석 보상 닫기")
        else: log("  출석 보상 없음(이미 출석?)")
        time.sleep(1.5)
        self.go_main()
        return True

    def open_quest(self):
        # 전투 메뉴: 시즌/이벤트 | 일일 | 주간 (던전·순찰대·섬멸전).
        # 시즌/이벤트 탭으로 열릴 때가 있고(12-10), 주점에서 첫 탭이 안 먹힐 때도 있어(12-10 섬멸전) 3번까지 다시 한다.
        for i in range(3):
            self.go_main()
            self.tap(975, 1330, "전투")
            n = self.wait(["quest", "back"], 8)
            if n == "quest": return True
            if n == "back":
                time.sleep(1)
                self.tap(540, 240, "일일 탭")
                if self.wait(["quest"], 6): return True
        return False

    def t_sarasu(self):
        if not self.open_quest(): self.snap("quest"); return False
        self.tap(164, 851, "스페셜 던전")
        if not self.wait(["sp_list"], 8): self.snap("sp_list"); return False
        # 사라스 카드를 누르면 아래에 층 목록이 펼쳐짐 → 6층(사용자가 고른 층)
        if not self.has("sarasu6"):
            self.tap(540, 960, "요새 첨탑 사라스")
            if not self.wait(["sarasu6"], 5): self.snap("sarasu6"); return False
        self.tap(584, 1265, "6층")
        if not self.wait(["sarasu"], 10): self.snap("sarasu"); return False
        self.tap(922, 1840, "소탕하기")
        if not self.wait(["sweep"], 6, dismiss=False): self.snap("sweep"); log("  소탕 창 안 열림"); return False
        if self.dry: self.tap(930, 291, "[dry] 소탕 창 닫기"); time.sleep(1.5); self.go_main(); return True
        self.tap(810, 1245, "MAX"); time.sleep(1)
        self.tap(586, 1575, "소탕 시작")
        time.sleep(3); self.grab()
        # 12-11: 오늘 이미 소탕해 열쇠가 없으면 '열쇠가 부족해 입장할 수 없습니다' 창 → 취소(확인은 구매로 갈 수 있어 안 누름), 완료로 봄
        if self.has("nokey"):
            self.tap(368, 1055, "열쇠 부족 → 취소(오늘 소탕 끝)"); time.sleep(1.5); self.go_main(); return True
        # 12-12: 소탕 뒤 AD BONUS 돌림판 5회가 dismiss 안에서 2분 넘게 걸려 60초 대기가 끝나 실패로 잡힘 → 넉넉히 기다리고,
        # 소탕 결과(RESULT)나 돌림판을 봤으면 소탕은 된 것으로 본다.
        seen = {"v": False}
        t0 = time.time(); ok = False
        while time.time() - t0 < 300:
            self.check_stop(); self.grab()
            if self.has("sarasu"): ok = True; break
            # 12-15: 돌림판 뒤 뒤로가기로 사라스 화면을 지나 SP던전 목록까지 오면 사라스(층 화면)를 영영 못 봐 5분을 다 기다렸음
            if seen["v"] and self.has("sp_list"): ok = True; break
            if self.has("result") or self.has("adfree") or self.has("reward_ad") or self.has("ad_close"): seen["v"] = True
            if not self.dismiss(): self.check_ar()
            time.sleep(1.0)
        if not ok and seen["v"]: log("  사라스 화면으로는 못 돌아왔지만 소탕 결과를 봄 → 완료"); ok = True
        if not ok: self.snap("sarasu_after")
        self.go_main()
        return ok

    def t_patrol(self):
        if not self.open_quest(): self.snap("quest"); return False
        self.tap(151, 1380, "순찰대")
        t0 = time.time(); sent = False
        while time.time() - t0 < 60:
            self.check_stop(); time.sleep(1.5); self.grab()
            if self.has("season_hero"): self.tap(540, 1755, "시즌 영웅 보상 획득")
            elif self.has("patrol_conf"): self.tap(714, 1059, "파견 확인")
            elif self.has("patrol_sent"): sent = True; log("  순찰대 파견함"); break
            elif self.has("patrol_area"): self.tap(840, 1380, "역참 타라 파견하기")
            elif self.has("patrol_rew"): self.tap(540, 1755, "순찰 보상 획득")
            elif self.has("patrol_form"):
                self.tap(228, 1727, "자동 편성"); time.sleep(1.5); self.tap(540, 1755, "편성 완료")
            elif self.has("patrol_busy"): log("  순찰 진행 중 → 그대로 둠"); sent = True; break
            else: self.dismiss()
        if not sent: self.snap("patrol")
        time.sleep(2)
        self.go_main()
        return sent

    def t_annihil(self):
        if not self.open_quest(): self.snap("quest"); return False
        self.tap(437, 1425, "섬멸전")
        t0 = time.time(); ok = False
        while time.time() - t0 < 90:
            self.check_stop(); time.sleep(1.2); self.grab()
            if self.has("annihil"): ok = True; break
            if self.has("sweep"):
                if self.dry: log("  [dry] 소환전 소탕 창까지 확인 → 중단"); self.go_main(); return True
                self.tap(578, 1572, "소환전 소탕 시작"); time.sleep(3)
            elif self.has("summon"): self.tap(883, 1666, "소환전 소탕하기")
            # 그날 첫 방문: '섬멸전 개방 0%' + 입장 버튼 화면(12-10) → 입장(녹화에서 사용자도 576,1712를 누름)
            elif self.has("summon_gate"): self.tap(540, 1712, "소환전 입장")
            else: self.dismiss()
        if not ok: self.snap("annihil"); log("  섬멸전 화면 안 열림"); self.go_main(); return False
        res = self.state.get("bosses", {})
        for name, bx, by in BOSSES:
            # 사용자 12-11: 인듀라를 건너뛰지 말 것 → 'skip'(입장·전투 시작 실패 등)은 다음 실행에서 다시 시도.
            # 건너뛰는 건 이긴 보스(win), 진 보스(lose, 12-09 사용자 결정), 오늘 횟수를 이미 쓴 보스(done)뿐.
            if res.get(name) in ("win", "lose", "done") and not self.force: continue
            r = self.boss(name, bx, by); log("  섬멸전 %s: %s" % (name, r))
            if r == "invfull":
                log("  아이템 창고가 가득 참 → 섬멸전 중단. 아이템을 팔거나 정리한 뒤 다시 실행하세요"); break
            if not self.dry: res[name] = r; self.done("bosses", res)
        self.go_main()
        left = [n for n, _, _ in BOSSES if res.get(n) not in ("win", "lose", "done")]
        if left: log("  섬멸전 남은 보스: " + ", ".join(left) + " → 다음 실행에서 다시"); return False
        return True

    def t_ingredients(self):
        return village_shop.Route(self, log).run()

    def boss(self, name, bx, by):
        diff = DIFF.get(name, "hell")
        if not self.wait(["annihil"], 30): self.go_main(); self.open_quest(); self.tap(437, 1425);
        if not self.wait(["annihil"], 20): return "skip"
        self.tap(bx, by, "보스 " + name); time.sleep(2.5); self.grab()
        if self.has("enemy_info"): self.tap(621, 1676, "적 정보 확인"); time.sleep(1.5); self.grab()
        if self.has("annihil"): log("  %s 입장 안 됨(오늘 횟수 이미 씀)" % name); return "done"
        if self.dismiss(): time.sleep(1.5); self.grab()
        hit = None
        for sw in (None, (956, 1589, 87, 1576), (87, 1576, 956, 1589), (87, 1576, 956, 1589)):
            if sw: self.swipe(*sw); time.sleep(1.5)
            self.grab(); hit = self.v.find_x(self.scr, diff, 1590, 1770, step=2)
            if hit: break
        if not hit:
            self.snap("nohell_" + name); log("  %s %s 카드 못 찾음" % (name, diff))
            self.tap(70, 65, "뒤로"); return "skip"
        self.tap(hit[0], hit[1] - 180, "%s (ncc %.2f)" % (diff, hit[2]))
        n = self.wait(["ann_confirm", "inv_full", "potion_pop"], 5, dismiss=False)
        if n == "potion_pop":
            # 12-14: 행동력이 모자라면 '행동력 회복 물약'(보유 물약, 무료) 창 → 수량 기본 1(+120)로 '사용'. 구매·다이아 아님.
            # MAX는 안 누름. 한 번 실행에 2개까지만.
            self.potions = getattr(self, "potions", 0) + 1
            if self.potions > 2:
                log("  행동력 물약 이미 2개 씀 → 그만"); self.tap(908, 590, "물약 창 X"); time.sleep(1.5); self.tap(70, 65, "뒤로"); return "skip"
            self.snap("potion_" + name); self.tap(540, 1440, "행동력 회복 물약 1개 사용(+120)"); time.sleep(3)
            for i in range(3):
                self.grab()
                if not self.dismiss(): break
                time.sleep(1.5)
            self.grab(); hit = self.v.find_x(self.scr, diff, 1590, 1770, step=2) or hit
            self.tap(hit[0], hit[1] - 180, "%s 다시 (물약 사용 뒤)" % diff)
            n = self.wait(["ann_confirm", "inv_full"], 5, dismiss=False)
        if n == "inv_full":
            # 12-12: 창고가 가득 차면 섬멸전 입장 때 '다이아로 창고 확장' 창이 뜸 → X로 닫고 섬멸전 전체 중단(사용자가 아이템 정리해야 함)
            self.inv_full = True; self.snap("invfull_" + name)
            self.tap(860, 675, "창고 가득 창 X(다이아 안 씀)"); time.sleep(1.5); self.tap(70, 65, "뒤로"); return "invfull"
        if not n:
            self.snap("noconfirm_" + name); self.tap(70, 65, "뒤로"); return "skip"
        if self.dry:
            self.tap(360, 1080, "[dry] 취소"); time.sleep(1.5); self.tap(70, 65, "뒤로"); time.sleep(2)
            return "dry"
        self.tap(712, 1075, "섬멸전 진행 확인")
        if not self.wait(["lobby", "ai_btn", "lobby_start"], 60): self.snap("nolobby_" + name); return "skip"
        time.sleep(1.5)
        self.tap(270, 1340, "AI 초대 버튼")
        if self.wait_ai_search():
            # 사용자 결정 12-10: 둘째 줄 친구는 날마다 바뀜 → 첫 줄 '섬멸전 추천 AI (보스) 토벌지원'
            time.sleep(0.8); self.tap(975, 640, "AI 초대(첫 줄: 섬멸전 추천 AI)"); time.sleep(1.5)
        else: log("  검색 창 안 열림")
        # 창 닫기 → 준비 완료 → 섬멸전 시작 (같은 자리)
        t0 = time.time(); started = False
        while time.time() - t0 < 60:
            self.check_stop(); self.grab()
            if self.has("battle"): started = True; break
            # 첫 탭 = 검색 창 닫기/준비 완료, 둘 다 준비되면 버튼이 '섬멸전 시작'(lobby_start)으로 바뀜 → 한 번 더(12-10)
            if self.has("lobby") or self.has("search") or self.has("lobby_start"): self.tap(540, 1790, "준비 완료/시작")
            self.check_ar()
            time.sleep(2.5)
        if not started and not self.wait(["battle"], 60, dismiss=False):
            self.snap("nobattle_" + name); log("  전투 시작 확인 못 함")
            self.check_ar(); self.grab()
            if not self.has("battle"): return "skip"
        return self.fight(name)

    def wait_ai_search(self):
        """12-24 패치: EVENT 동료 탭 아래 두 번째 메뉴가 기존 AI 검색이다."""
        screen = self.wait(["search", "ai_event_menu"], 6, dismiss=False)
        for _ in range(2):
            if screen != "ai_event_menu":
                break
            time.sleep(.8)
            self.grab()
            if self.has("search"):
                return True
            if not self.has("ai_event_menu"):
                return False
            self.tap(105, 710, "EVENT 아래 두 번째 메뉴(기존 AI 검색)")
            screen = self.wait(["search"], 5, dismiss=False)
            if not screen and self.has("ai_event_menu"):
                screen = "ai_event_menu"
        return screen == "search"

    def fight(self, name):
        """전투: AUTO 켜고 VICTORY까지"""
        t0 = time.time(); last_auto = 0; lost_since = None
        while time.time() - t0 < 2400:   # Hell은 AI와 둘이라 15분 넘게 걸림(12-10 인듀라 36턴 이상)
            self.check_stop(); time.sleep(2); self.grab()
            if self.has("victory"):
                # 확인 버튼은 VICTORY 연출·버프 안내가 끝난 뒤(약 6초) 나온다 → 버튼(vic_ok)이 보일 때만 누르고,
                # 섬멸전 화면으로 돌아올 때까지 반복(12-10: 미리 누른 탭이 안 먹혀 결과창을 뒤로가기로 닫았음)
                t1 = time.time()
                while time.time() - t1 < 90:
                    self.check_stop(); self.grab()
                    if self.has("annihil"): break
                    if self.has("vic_ok"): self.tap(540, 1805, "VICTORY 확인")
                    time.sleep(1.5)
                else:
                    self.snap("after_victory_" + name)
                return "win"
            if self.has("battle"):
                lost_since = None
                if not self.auto_on() and time.time() - last_auto > 6:
                    self.tap(926, 55, "AUTO 켜기"); last_auto = time.time()
                continue
            if self.has("annihil"): log("  VICTORY 없이 섬멸전 화면 → 패배로 봄"); return "lose"
            # 12-15 인듀라 Extreme 패배: FAILED 화면(확인) → '다시 도전하겠습니까?' 창 → 취소(스테이지 목록). 재도전(확인)은 안 누름.
            # 전엔 이 화면을 몰라 40초 뒤 추정 탭 → 재도전 창에서 멈춤.
            if self.has("failed") or self.has("retry_pop"):
                self.snap("failed_" + name); t1 = time.time()
                while time.time() - t1 < 60:
                    self.check_stop(); self.grab()
                    if self.has("annihil"): break
                    if self.has("retry_pop"): self.tap(370, 1124, "다시 도전? → 취소")
                    elif self.has("failed"): self.tap(540, 1815, "FAILED 확인")
                    elif self.has("lobby") or self.has("ai_btn") or self.has("lobby_start"): self.tap(70, 65, "로비 → 뒤로")
                    time.sleep(2)
                log("  %s 패배" % name); return "lose"
            self.check_ar()
            if lost_since is None: lost_since = time.time()
            elif time.time() - lost_since > 40:   # 전투도 승리도 아닌 화면이 오래 → 패배 화면으로 보고 확인 위치 누르기
                self.snap("after_" + name); self.tap(540, 1815, "결과 화면 확인(추정)"); lost_since = time.time()
        self.snap("timeout_" + name); return "lose"

    def mission_link(self):
        # Old 0.65 match selected the similar weekly title at y503. Prefer the
        # current daily lettering; verify destination, never trust a guessed tap.
        # Match the question mark and 일일 without the shared 임무 suffix.
        hit=self.v.find_x(self.scr,"mission_daily_q",250,620,x0=660,x1=800,step=2,ncc=.88)
        if hit:return hit
        hit=self.v.find_x(self.scr,"mission_btn_air",250,620,x0=660,x1=850,step=2,ncc=.88)
        if hit:return hit
        return self.v.find_x(self.scr,"mission_btn",150,700,x0=600,step=2,ncc=.85)

    def open_mission(self):
        """Find the actual daily link and confirm the daily mission page."""
        self.grab()
        if self.has("mission"):return True
        self.go_main()
        for _ in range(2):
            self.grab();hit=self.mission_link()
            if not hit:
                self.snap("mission_link_missing");log("  일일 임무 제목 확인 실패 → 주간 임무/추정 위치를 누르지 않음")
                return False
            self.tap(hit[0],hit[1],"일일 임무 (검증 %.2f)" % hit[2])
            if self.wait(["mission"],8):return True
            self.snap("mission_link_wrong_destination");self.go_main()
        return False

    def t_ale(self):
        """바냐 에일(사용자 12-17): 일일 임무 목록의 '<일일> 바냐에일 획득' 줄 → 바로 가기 → 바로 수령('바냐에일 xN').
        주점 술통 말풍선은 카메라·시간에 따라 안 보이는 날이 있어(12-15 실패) 이 길을 먼저 쓴다.
        줄 자리는 날마다 바뀌고(완료한 임무는 아래로 내려가 흐려짐) → 글자를 찾아서 그 줄의 바로 가기(x 895, 글자 y+102)."""
        self.go_main()
        if self.has("ale_none"): log("  술통에 금지 표시 → 이미 받음"); return True
        if self.open_mission():
            time.sleep(1)
            for i in range(4):
                self.grab()
                hit = self.v.find_x(self.scr, "ale_row", 350, 1650, x0=300, x1=620, step=2, ncc=0.85)
                if hit:
                    self.tap(895, hit[1] + 102, "바냐에일 획득 → 바로 가기 (%.2f)" % hit[2])
                    got = self.wait(["ale_got"], 15, dismiss=False)
                    time.sleep(1); self.grab(); self.snap("ale_got" if got else "ale_after")
                    self.tap(560, 1320, "에일 획득 표시 닫기"); time.sleep(2)
                    self.go_main()
                    if got: log("  바냐 에일 받음(임무 바로 가기)"); return True
                    break
                self.swipe(540, 1450, 540, 900, 600); time.sleep(1.5)   # 목록 아래쪽 확인
            else:
                log("  일일 임무 목록에 바냐에일 줄(진행 중) 없음 → 이미 받았거나 목록 밖")
            self.go_main()
            if self.has("ale_none"): log("  술통 금지 표시 확인 → 이미 받음"); return True
        return self.ale_bubble()

    def ale_bubble(self):
        """바냐 에일 획득(사용자 녹화 12-14, rec/1214_free): 주점 카운터 술통 위 말풍선.
        받을 수 있으면 술병 말풍선(`ale_have`), 다 받았으면 금지 표시(`ale_none`). 카메라 위치에 따라 말풍선 x가
        270~370으로 달라서 옆으로 밀며 찾는다. 말풍선은 다른 캐릭터 말풍선처럼 잠깐씩 사라지기도 해 30초까지 기다림.
        누르면 술 따르는 장면 → '바냐에일 xN'(`ale_got`) → 빈 곳 눌러 닫기. 무료 보상이라 소모 없음."""
        self.go_main()
        t0 = time.time(); tapped = 0
        while time.time() - t0 < 30:
            self.check_stop(); self.grab()
            h = self.v.find_x(self.scr, "ale_have", 550, 850, x0=100, x1=550, ncc=0.5)
            n = self.v.find_x(self.scr, "ale_none", 550, 850, x0=100, x1=550, ncc=0.5)
            hv, nv = (h[2] if h else 0), (n[2] if n else 0)
            if nv >= 0.85 and nv > hv:
                log("  바냐 에일 " + ("받음" if tapped else "이미 받음(금지 표시)")); return True
            if hv >= 0.85 and hv > nv and tapped < 3:
                tapped += 1
                self.tap(h[0], h[1], "바냐 에일 술통 말풍선 (%.2f)" % hv)
                got = self.wait(["ale_got"], 10, dismiss=False)
                time.sleep(1); self.grab(); self.snap("ale_got" if got else "ale_after")
                self.tap(560, 1320, "에일 획득 표시 닫기"); time.sleep(2)
                if got: log("  바냐 에일 받음"); self.go_main(); return True
                self.go_main(); continue
            if not self.is_main(): self.go_main()
            time.sleep(1.5)
        self.snap("ale_nobubble"); log("  술통 말풍선이 30초 동안 안 보임 → 화면 확인(frames/ale_nobubble)"); return False

    def gacha_banner(self):
        return any(self.has(name) for name in ("gacha_7ds", "gacha_custom", "gacha_freetag"))

    def gacha_draw(self):
        """무료 1회(사용자 녹화 12-14): '1일 2회 무료' 표시(`gacha_freetag`)가 있을 때만 1회 뽑기를 누르면
        '영웅 소환을 선택해 주세요' 창 = 왼쪽 (AD)FREE (n/2), 오른쪽 다이아 3. **왼쪽 (AD)FREE만 누른다.**
        연출 중엔 오른쪽 위 SKIP, 결과 화면의 '돌아가기'(`gacha_back`)로 배너로 복귀.
        결과 화면 오른쪽 '다시 뽑기'는 다이아 3이라 절대 안 누름. 결과 화면 오른쪽 위는 코인 상점 → 결과가 보이면 SKIP 자리를 안 누름."""
        self.grab()
        # The user may leave the already-open free-choice popup on screen.
        # Never close it and search unrelated banners before continuing.
        if not self.has("gacha_adfree"):
            if not self.has("gacha_freetag"): return "nofree"
            self.tap(377, 1580, "1회 뽑기 (무료 표시 확인함)")
            if not self.wait(["gacha_adfree"], 6, dismiss=False):
                self.snap("gacha_nopop"); log("  무료 선택 창 안 뜸 → 아무것도 안 누르고 돌아감"); return "fail"
        self.snap("gacha_pop_free")
        self.grab()
        if not self.has("gacha_adfree"): return "fail"
        self.tap(345, 1055, "(AD)FREE 무료 뽑기")   # 다이아 버튼(오른쪽 730,1055)은 절대 안 누름
        t0 = time.time()
        while time.time() - t0 < 90:
            self.check_stop(); time.sleep(1.2); self.grab()
            if self.has("gacha_back"):
                time.sleep(1); self.grab(); self.snap("gacha_result")
                self.tap(360, 1645, "돌아가기"); time.sleep(4); return "ok"
            if self.v.has(self.scr, "gacha_skip", mad=70):
                self.tap(1010, 60, "SKIP")
            # Unknown/result layouts must not trigger a blind top-right tap:
            # the result screen puts its coin shop at the same position.
        self.snap("gacha_timeout"); log("  뽑기 결과 화면을 못 찾음"); return "fail"

    def t_gacha(self):
        """캐릭터 무료 뽑기 2회(사용자 12-13·녹화 12-14): 뽑기 → <일곱개의 대죄> 커스텀/기존 뽑기 배너 → gacha_draw() 두 번.
        '1일 2회 무료' 표시가 없으면(다 씀) 1회 뽑기 버튼(다이아 3)을 누르지 않는다."""
        self.grab()
        if self.gacha_banner() or self.has("gacha_adfree"):
            log("  현재 무료 뽑기 배너/선택창에서 이어 진행")
        else:
            self.go_main()
            self.tap(620, 1870, "뽑기"); time.sleep(4); self.grab()
        for i in range(3):   # 들어갈 때 광고 창(아래 '오늘은 그만보기')이 뜸 → X
            if not self.has("gacha_pop"): break
            self.tap(1030, 128, "뽑기 광고 창 X"); time.sleep(2.5); self.grab()
        found = False
        for i in range(14):
            self.check_stop(); self.grab()
            if self.gacha_banner() or self.has("gacha_adfree"):
                found = True; break
            self.tap(1040, 830, "다음 배너"); time.sleep(3)
        if not found:
            self.snap("gacha_nobanner"); log("  <일곱개의 대죄> 뽑기 배너 못 찾음"); self.tap(110, 1870, "주점"); time.sleep(3); return False
        ok = False
        for i in range(3):
            if self.state.get("gacha_n", 0) >= 2: ok = True; break
            if not self.wait(["gacha_7ds", "gacha_custom", "gacha_freetag", "gacha_adfree"], 15, dismiss=False): self.snap("gacha_lost"); break
            r = self.gacha_draw()
            if r == "ok": self.done("gacha_n", self.state.get("gacha_n", 0) + 1); log("  무료 뽑기 %d/2" % self.state["gacha_n"])
            elif r == "nofree":
                self.snap("gacha_free_unverified")
                log("  무료 표시 미확인 → 소진으로 단정하지 않고 미완료 유지(유료 버튼 안 누름)"); break
            else: break
        self.tap(110, 1870, "주점"); time.sleep(3)
        self.go_main()
        return ok

    def t_friends(self):
        for i in range(2):   # 12-11: 첫 탭이 협동전 초대 창 등에 먹힘 → 한 번 더
            self.go_main()
            self.tap(*NAV["메뉴"], why="메뉴")
            if self.wait(["menu"], 6): break
        else: self.snap("menu"); return False
        self.tap(780, 450, "친구")
        if not self.wait(["friends"], 6): self.snap("friends"); return False
        self.tap(450, 1650, "모두 보내기"); time.sleep(2.5)
        self.go_main()
        return True

    def t_mission(self):
        ok=self.open_mission()
        time.sleep(1);self.grab();log("  일일 임무 화면: "+self.snap("mission"))
        return ok

    def run(self, only=None):
        log("실행 코드: %s / 일일 기록: %s" % (os.path.abspath(__file__),self.state_path))
        log("=== 일일 봇 시작 (%s) ===" % (",".join(only) if only else "전체"))
        for t in TASKS:
            if only and t not in only and not (t == "ingredients" and "annihil" in only): continue
            # mission(일일 임무 화면 띄우기)은 마지막 결과 확인용이라 매번 함(사용자 12-11)
            if t != "mission" and self.state.get(t) is True and not self.force: log("[%s] 오늘 이미 함 → 건너뜀" % t); continue
            log("[%s] 시작" % t)
            try:
                ok = getattr(self, "t_" + t)()
            except Stop: raise
            except Exception as e:
                ok = False; log("  예외: %r" % e); self.snap("exc_" + t)
            log("[%s] %s" % (t, "완료" if ok else "실패 — 다음 작업으로"))
            if ok and not self.dry: self.done(t)
            else:
                try: self.go_main()
                except Stop: raise
        names = {"ale": "바냐 에일", "gacha": "무료 뽑기", "sales": "매출 정산", "adbonus": "AD BONUS", "guild": "기사단 출석", "sarasu": "사라스 소탕", "patrol": "순찰대",
                 "annihil": "섬멸전", "ingredients": "할인 식재료", "friends": "친구 코인", "mission": "일일 임무"}
        log("--- 오늘 결과 ---")
        if getattr(self, "inv_full", False): log("  ※ 아이템 창고 가득 참 — 정리해야 섬멸전 진행 가능")
        for t in TASKS:
            log("  %-10s %s" % (names.get(t, t), "완료" if self.state.get(t) is True else "안 됨"))
        b = self.state.get("bosses", {})
        if b: log("  섬멸전: " + ", ".join("%s %s" % (n, {"win": "승", "lose": "패", "done": "이미 함"}.get(b.get(n), "남음")) for n, _, _ in BOSSES))
        towns = self.state.get("ingredient_towns", {})
        if towns:
            count = sum(v == "bought" for v in towns.values())
            log("  식재료 구매 %d/6곳, %s골드" % (count, format(count * 280000, ",")))
            log("  " + ", ".join(t + " " + {"bought":"구매", "sold":"매진", "pending":"결제 확인 필요"}.get(towns.get(t), "미완료") for t in village_shop.TOWNS))
        log("  무료 뽑기: %d/2 (봇이 한 횟수)" % self.state.get("gacha_n", 0))
        log("  돌림판: %d/5" % self.state.get("roulette", 0))
        log("=== 일일 봇 끝 ===")


def main():
    a = sys.argv[1:]
    if not a: print(__doc__); return
    if a[0] == "mkanchors": vision.make_anchors(a[1]); return
    if a[0] == "test":
        v = vision.Vision(); s = vision.to_arr(Image.open(a[1]))
        for n in v.tpl: print("%-13s ncc=%.2f mad=%5.1f %s" % ((n,) + v.score(s, n) + ("<-" if v.has(s, n) else "",)))
        return
    b = Bot(force="--force" in a, dry="--dry" in a)
    if a[0] == "detect":
        b.grab(); print("anchors:", b.v.which(b.scr), " auto_on:", b.auto_on()); return
    if a[0] == "run":
        only = None
        if "--only" in a: only = a[a.index("--only") + 1].split(",")
        if os.path.exists(STOP): os.remove(STOP)
        try: b.run(only)
        except (Stop, KeyboardInterrupt): log("정지")


if __name__ == "__main__":
    main()
