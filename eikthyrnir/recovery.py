"""에이크 전용 화면 정지 복구. 같은 프로세스·같은 전투를 홈 왕복으로 다시 그린다."""
import datetime
import contextlib
import os
import sys
import json
from pathlib import Path
import subprocess
import time

import numpy as np

from pybattle.core import ADB, SERIAL, Stop

PACKAGE = 'com.netmarble.nanakr'
ACTIVITY = PACKAGE + '/com.netmarble.fpplugin.FPActivity'


class ScreenRecovered(Exception):
    """Restart only the observation loop, never a pending card decision."""


class HostResumed(ScreenRecovered):
    """Discard only pre-sleep observation and restart its timeout."""


class HostClock:
    def __init__(self): self.previous = None

    def observe(self, wall, monotonic):
        previous, self.previous = self.previous, (wall, monotonic)
        if previous is None: return False
        wall_gap, active_gap = wall-previous[0], monotonic-previous[1]
        # macOS monotonic normally excludes sleep; also handle scheduler suspension.
        return wall_gap-active_gap > 5 or active_gap > 30 or wall_gap < -5


@contextlib.contextmanager
def keep_awake(enabled=True):
    process = None
    if enabled and sys.platform == 'darwin':
        # Lifetime is this bounded run only. No system settings changes or lid override.
        process = subprocess.Popen(['/usr/bin/caffeinate', '-i', '-w', str(os.getpid())],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        yield
    finally:
        if process is not None:
            process.terminate()
            try: process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                process.kill(); process.wait()


class FreezeWatch:
    def __init__(self, seconds=30):
        self.seconds = seconds
        self.reset()

    def reset(self):
        self.image = None
        self.since = None
        self.sampled = -float('inf')

    def observe(self, image, now, eligible=True):
        if not eligible:
            self.reset()
            return False
        if now - self.sampled < 1:
            return self.since is not None and now - self.since >= self.seconds
        self.sampled = now
        sample = np.asarray(image[::8, ::8], dtype=np.uint8)
        if self.image is None or not np.array_equal(sample, self.image):
            self.image = sample.copy()
            self.since = now
        return now - self.since >= self.seconds


class FreezeRecoveryMixin:
    MAX_RECOVERIES = 2
    RECOVERY_SECONDS = 15
    STATIC_MENUS = ('stage_list', 'party_btn', 'start_btn', 'potion_pop', 'potion_pop2',
                    'unlock_pop', 'used_ok', 'sleep', 'victory', 'defeat')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.freeze_watch = FreezeWatch()
        self.host_clock = HostClock()
        self.host_resumes = 0
        self.host_pid = None
        self.freeze_active = False
        self.freeze_mode = None
        self.freeze_recoveries = 0
        self.freeze_busy = False

    def _command(self, *args):
        result = subprocess.run([ADB, '-s', SERIAL, *args], capture_output=True,
                                text=True, timeout=15, check=True)
        if 'Error:' in result.stdout:
            raise RuntimeError(result.stdout.strip())
        return result.stdout

    def _checked_wait(self, seconds):
        until = time.monotonic() + seconds
        while time.monotonic() < until:
            self.check_stop()
            time.sleep(min(.25, max(0, until - time.monotonic())))

    def _pause_visible(self):
        # Both buttons must be present. Never infer a return/quit button from colour alone.
        return self.has_any(['pause_return']) and self.has_any(['pause_quit'])

    def _freeze_event(self, row):
        row['t'] = datetime.datetime.now().astimezone().isoformat()
        with (Path(self.here) / 'freeze_events.jsonl').open('a', encoding='utf-8') as stream:
            stream.write(json.dumps(row, ensure_ascii=False) + '\n')

    def _recover_screen(self):
        self.check_stop()
        if self.freeze_recoveries >= self.MAX_RECOVERIES:
            self.snap('freeze_limit')
            self.log('  화면 정지 복구 한 판 2회 한도 → 안전 정지')
            raise Stop()
        try:
            pid = self._command('shell', 'pidof', PACKAGE).strip()
            activity = self._command('shell', 'dumpsys', 'activity', 'activities')
        except Exception as error:
            self.log('  복구 전 연결/프로세스 확인 실패 → 정지: %s' % error)
            raise Stop() from error
        foreground = [line for line in activity.splitlines() if 'topResumedActivity=' in line]
        if not pid or len(pid.split()) != 1:
            self.log('  게임 프로세스 없음/변경 → 자동 재입장 없이 정지')
            raise Stop()
        if not any(ACTIVITY in line for line in foreground):
            # AR/Play Store belongs to existing check_ar(), not this watchdog.
            self.freeze_watch.reset()
            return False
        self.freeze_recoveries += 1
        event = {'mode': self.freeze_mode, 'recovery': self.freeze_recoveries, 'pid': pid,
                 'before': self.snap('freeze_%d_before' % self.freeze_recoveries), 'status': 'started'}
        self._freeze_event(event.copy())
        self.log('  화면 30초 동일 → 홈→게임 복귀 (%d/%d, 같은 전투 유지)' %
                 (self.freeze_recoveries, self.MAX_RECOVERIES))
        self.freeze_busy = True
        try:
            self._command('shell', 'input', 'keyevent', '3')
            try:
                self._checked_wait(1.5)
            finally:
                # Even a user stop while on Home brings their existing game back first.
                self._command('shell', 'am', 'start', '-n', ACTIVITY)
            self.check_stop()
            if self._command('shell', 'pidof', PACKAGE).strip() != pid:
                raise RuntimeError('게임 PID가 변경됨')
            deadline = time.monotonic() + self.RECOVERY_SECONDS
            previous = None
            pause_taps = 0
            while time.monotonic() < deadline:
                self._checked_wait(.8)
                super().grab()  # raw capture: no recursive watchdog or stale card decision
                if self._pause_visible():
                    if pause_taps >= 3:
                        raise RuntimeError('일시정지 돌아가기 응답 없음')
                    self.tap(540, 820, '정지 복구: 확인된 전투 메뉴 돌아가기')
                    pause_taps += 1
                    previous = None
                    continue
                sample = self.scr[::8, ::8].astype(np.uint8)
                moving = previous is not None and not np.array_equal(sample, previous)
                if self.result_screen() or (self.phase() > 0 and moving):
                    event.update(status='recovered', after=self.snap('freeze_%d_after' % self.freeze_recoveries))
                    self._freeze_event(event)
                    self.freeze_watch.reset()
                    self.log('  화면 복구 확인: 같은 PID, 전투/결과 화면 재판독')
                    return True
                previous = sample.copy()
            raise RuntimeError('복귀 뒤 전투 화면/움직임 확인 시간 초과')
        except Stop:
            event.update(status='stopped')
            self._freeze_event(event)
            raise
        except Exception as error:
            event.update(status='failed', error=str(error), after=self.snap('freeze_failed'))
            self._freeze_event(event)
            self.log('  화면 복구 실패 → 새 입장/포기 없이 정지: %s' % error)
            raise Stop() from error
        finally:
            self.freeze_busy = False

    def _wait_for_open_lid(self):
        if sys.platform != 'darwin': return
        # A maintenance DarkWake can run Python while the lid is still closed.
        # Wait for a real return to play rather than treating its dim HUD as lost.
        deadline = time.time()+1800
        announced = False
        while True:
            self.check_stop()
            state = subprocess.run(['/usr/sbin/ioreg', '-r', '-n', 'IOPMrootDomain', '-d', '1'],
                                   capture_output=True, text=True, timeout=3, check=True).stdout
            if '"AppleClamshellState" = Yes' not in state: return
            if not announced:
                self.log('  맥 덮개 닫힘 → 열릴 때까지 전투 입력 대기(최대 30분)')
                announced = True
            if time.time() >= deadline: raise Stop()
            self._checked_wait(2)

    def grab(self):
        super().grab()
        if not getattr(self, 'freeze_active', False) or self.freeze_busy:
            return self.scr
        self.check_stop()
        if self.host_clock.observe(time.time(), time.monotonic()):
            self.freeze_watch.reset()
            self.bad = set()
            self._same = 0
            self.host_resumes += 1
            if self.host_resumes > 3:
                self.log('  반복된 호스트 중단/복귀 → 안전 정지')
                raise Stop()
            self._wait_for_open_lid()
            super().grab()  # Discard the DarkWake/dim capture too.
            self.host_clock.previous = (time.time(), time.monotonic())
            pid = self._command('shell', 'pidof', PACKAGE).strip()
            if not pid or (self.host_pid is not None and pid != self.host_pid):
                self.log('  맥 복귀 뒤 게임 프로세스 변경 → 정지')
                raise Stop()
            self.host_pid = pid
            self._freeze_event({'status': 'host_resumed', 'mode': self.freeze_mode,
                                'screenshot': self.snap('host_resumed')})
            self.log('  맥 잠자기/실행 중단 후 복귀 → 이전 화면·대기 시간 폐기, 같은 전투 재관측')
            raise HostResumed()
        due = self.freeze_watch.observe(self.scr, time.monotonic(),
                                        not self.has_any(self.STATIC_MENUS))
        # Record stillness during card input too, but recover only at observation boundaries.
        # Otherwise an interrupted P2/P4 decision could continue against a different phase.
        if self.freeze_mode in ('enter', 'turn'):
            if self._pause_visible():
                self.tap(540, 820, '확인된 전투 메뉴 돌아가기')
                self._checked_wait(.8)
                self.freeze_watch.reset()
                raise ScreenRecovered()
            if due and self._recover_screen():
                raise ScreenRecovered()
        return self.scr

    def enter(self, timeout=120):
        self.freeze_recoveries = 0
        self.host_resumes = 0
        self.host_pid = self._command('shell', 'pidof', PACKAGE).strip() or None
        self.freeze_watch.reset()
        self.freeze_active = True
        self.freeze_mode = 'enter'
        pause_retries = 0
        try:
            while True:
                try:
                    entered = super().enter(timeout)
                    if not entered:
                        self.freeze_active = False
                    return entered
                except HostResumed:
                    continue
                except ScreenRecovered:
                    pause_retries += 1
                    if pause_retries > self.MAX_RECOVERIES + 3:
                        self.log('  반복된 복구/일시정지 화면 → 정지')
                        raise Stop()
                    # Fresh deadline and scene classification; no repeated entry gesture here.
        except BaseException:
            self.freeze_active = False
            raise
        finally:
            self.freeze_mode = None

    def wait_turn(self, timeout=90):
        self.freeze_mode = 'turn'
        retries = 0
        try:
            while True:
                try:
                    return super().wait_turn(timeout)
                except HostResumed:
                    continue
                except ScreenRecovered:
                    retries += 1
                    if retries > self.MAX_RECOVERIES + 3:
                        self.log('  반복된 복구/일시정지 화면 → 정지')
                        raise Stop()
                    # Keep self.mem/turn_no; only discard wait_turn's old hand/stability reads.
        finally:
            self.freeze_mode = None

    def fill_rest(self):
        try:
            return super().fill_rest()
        except HostResumed:
            return  # Battle's next wait_turn reclassifies partial slots.

    def main(self, argv):
        cmd = argv[1] if len(argv) > 1 else 'run'
        with keep_awake(cmd == 'run'):
            return super().main(argv)

    def battle(self, max_turns=40):
        self.freeze_active = True
        try:
            return super().battle(max_turns)
        finally:
            self.freeze_active = False
            self.freeze_mode = None
