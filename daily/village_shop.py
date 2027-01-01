"""Discounted village ingredients. Only a verified seven-item gold basket may be paid."""
import datetime
import time
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image
import vision

TOWNS = ("바냐 마을", "달말리 마을", "역참 타라", "바이젤 마을", "오단 마을", "리오네스 성")
REFS = Path(__file__).with_name("shop_refs")
POS = dict(world=(812,1520), chapter=(824,1514), teleport=(921,37), list=(910,260),
           heart=(451,147), closed=(43,1556), general=(40,898), materials=(4,1260), bulk=(850,1862),
           cancel=(865,1860), diamonds=(220,1856), merchant=(104,1040))
POS["return"] = (350,876)
POS.update({"town%d" % i: (432,855) for i in range(6)})


@lru_cache(None)
def template(key):
    with Image.open(REFS / (key + ".png")) as image:
        return vision.to_arr(image)


def matches(screen, key, pos=None, threshold=.83, mad=32):
    x, y = pos if pos is not None else POS[key]
    ref = template(key)
    h, w = ref.shape[:2]
    if key == "closed":
        # Background is the 3D village, only the four white squares are fixed.
        active = ref.min(axis=2) > 233
        return (screen[y:y+h, x:x+w].min(axis=2)[active] > 190).mean() > .88
    offsets = (0,1,-1,2,-2) if key in ("merchant","price","lowprice","lastprice") else (0,)
    for dy in offsets:
        n, diff = vision.compare(screen[y+dy:y+dy+h, x:x+w], ref)
        if n >= threshold and diff <= mad:
            return True
    return False


class ShopError(Exception):
    pass


class Route:
    def __init__(self, bot, log):
        self.b, self.log = bot, log

    def see(self, *keys, timeout=20):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            self.b.check_stop()
            s = self.b.grab()
            if self.b.has("sleep"):
                self.b.tap(540, 650, "절전 해제")
                time.sleep(2)
                continue
            if all(matches(s, key) for key in keys):
                return s
            time.sleep(.55)
        raise ShopError("화면 확인 실패 " + ", ".join(keys))

    def tap(self, x, y, delay=1):
        self.b.tap(x, y)
        time.sleep(delay)

    def enter(self, i):
        self.see("chapter")
        self.tap(905, 1580, 2.3)
        self.see("teleport")
        self.tap(984, 105)
        self.see("list")
        self.tap(975, 321 + i*185, 3)
        self.see("chapter", "town%d" % i)
        self.tap(540, 858, 8)
        self.see("world", "heart", "closed")
        time.sleep(2)
        self.tap(88, 1597, 1.5)
        if matches(self.b.grab(), "closed"):
            self.tap(88, 1597, 1.5)
        self.see("general")
        self.tap(92, 915, 3)
        self.see("merchant", "materials", "bulk", timeout=45)
        time.sleep(.8)

    def leave_shop(self):
        self.see("merchant", "materials")
        if matches(self.b.scr, "cancel"):
            self.tap(950, 1883)
        self.see("bulk", "merchant")
        self.tap(60, 64, 2)
        self.see("heart", "world")
        self.tap(900, 1580, 5)
        self.see("chapter")

    def home(self):
        self.see("chapter")
        self.tap(110, 1800)
        self.see("return")
        self.tap(710, 1050, 5)
        self.see("world")

    def select(self):
        s = self.see("materials", "merchant", "bulk")
        if sold(s):
            return "sold"
        if not prices(s, False):
            raise ShopError("할인 단가 2,000골드 또는 재고 20개 미확인")
        self.tap(950, 1885)
        self.see("cancel", "diamonds", "materials")
        for x in (365, 636, 900):
            self.tap(x, 1330, .55)
        self.see("subtotal", "cancel", "materials", timeout=4)
        self.b.check_stop()
        self.b.swipe(650, 1730, 650, 1220, 480)
        time.sleep(1.5)
        s = self.see("subtotal", "cancel", "materials")
        if not prices(s, True):
            raise ShopError("재료 4~7번 할인 가격·재고 확인 실패")
        for x, y in ((365,1300), (635,1300), (900,1300), (365,1620)):
            self.tap(x, y, .55)
        self.see("total", "cancel", "materials", timeout=4)
        self.tap(766, 1886)
        s = self.see("title", "pay", timeout=5)
        if not valid_order(s):
            raise ShopError("구매 확인창 품목·수량 또는 금액 불일치")
        return "ready"

    def purchase(self, town):
        if self.select() == "sold":
            self.log("  %s 첫 줄 매진, 구매 생략" % town)
            return "sold"
        self.b.snap("order_" + town)
        if self.b.dry:
            self.tap(905, 466)
            return "dry"
        # Journal before the one irreversible tap. Never repeat an uncertain payment.
        if not valid_order(self.b.grab()) or not self.today():
            raise ShopError("결제 직전 확인 실패")
        self.mark(town, "pending")
        self.tap(540, 1427, 2)
        s = self.see("merchant", "materials", "bulk", timeout=8)
        if not sold(s):
            raise ShopError("결제 이후 매진 확인 실패")
        self.b.snap("purchased_" + town)
        self.log("  %s 식재료 7종 × 20개 구매 완료 (280,000골드)" % town)
        return "bought"

    def today(self):
        return Path(self.b.state_path).stem == datetime.date.today().isoformat()

    def mark(self, town, status):
        self.b.done("ingredient_towns", dict(self.b.state.get("ingredient_towns", {}), **{town: status}))

    def run(self):
        b = self.b
        if "win" not in b.state.get("bosses", {}).values() or not self.today():
            self.log("  오늘 섬멸전 승리 기록 없음 → 식재료 구매 생략")
            return False
        if getattr(b, "inv_full", False):
            return False
        records = b.state.get("ingredient_towns", {})
        if "pending" in records.values():
            self.log("  미확인 결제 있음 → 자동 재결제 안 함")
            return False
        remaining = [i for i, t in enumerate(TOWNS) if records.get(t) not in ("sold", "bought")]
        if not remaining:
            return True
        try:
            if not matches(b.grab(), "chapter"):
                b.go_main()
                self.see("world")
                self.tap(900, 1580, 6)
            for i in remaining:
                town = TOWNS[i]
                self.log("  잡화 상점 방문 " + town)
                self.enter(i)
                status = self.purchase(town)
                if not b.dry:
                    self.mark(town, status)
                self.leave_shop()
            self.home()
            return True
        except ShopError as e:
            self.log("  식재료 구매 중단 %s %s" % (e, b.snap("shop_stop")))
            # A village also has the eye icon that go_main treats as the tavern.
            # Exit a known shop explicitly, without dismissing an unknown payment.
            try:
                if matches(b.grab(), "title") and matches(b.scr, "pay"):
                    self.tap(905, 466)
                if matches(b.grab(), "merchant") and matches(b.scr, "materials"):
                    self.leave_shop()
                if matches(b.grab(), "chapter"):
                    self.home()
            except ShopError as recovery:
                self.log("  주점 복귀 확인 실패 %s" % recovery)
            return False

POS.update(subtotal=(231,1853), total=(231,1853), title=(415,427), pay=(381,1384),
           zero=(247,1279), gold=(556,1279))


def prices(screen, bottom):
    key, y = ("lowprice", 1400) if bottom else ("price", 1432)
    if not all(matches(screen, key, (x, y), .92, 14) for x in (285,551,816)):
        return False
    return not bottom or (matches(screen,"lastprice",(285,1720),.94,12)
                          and matches(screen,"empty",(503,1550),.9,15))


def sold(screen):
    return all(matches(screen, "soldtext", (x,1305), .78, 30)
               and matches(screen, "out", (x-61,1475), .86, 20)
               for x in (341,607,872))


def valid_order(s):
    if not all(matches(s,k,threshold=.96,mad=8) for k in ("title","pay","zero","gold")):
        return False
    # Require exact gold and diamond digits, even if a single changed digit
    # still scores well against the surrounding button.
    for key in ("zero", "gold"):
        x,y = POS[key]
        ref = template(key)
        delta = np.abs(s[y:y+len(ref), x:x+ref.shape[1]] - ref)
        if np.count_nonzero(delta.mean(axis=2) > 50) > 20:
            return False
    for i in range(7):
        dx, dy = (i%4)*204, (i//4)*204
        if not matches(s,"basket",(274+dx,640+dy),.82,28):
            return False
        # The quantity is outlined in black against varying food artwork.
        ref = template("count%d" % i)
        digits = s[755+dy:795+dy, 263+dx:315+dx]
        white = ref.min(axis=2) > 230
        dark = ref.max(axis=2) < 28
        # Exclude light/dark food pixels that are not part of the glyph.
        other = template("other%d" % i)
        white &= other.min(axis=2) > 230
        dark &= other.max(axis=2) < 28
        if (digits.min(axis=2)[white] < 190).mean() > .04:
            return False
        if (digits.max(axis=2)[dark] > 80).mean() > .12:
            return False
    for key,x,y in (("unused",755,844), ("blank",140,1040)):
        ref = template(key)
        if np.count_nonzero(np.abs(s[y:y+len(ref),x:x+ref.shape[1]]-ref).mean(axis=2) > 35) > 60:
            return False
    return True
