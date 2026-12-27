"""화면 정지·홈 복귀·같은 PID·한도·턴 재관측을 ADB 없이 검증한다."""
import unittest
from unittest.mock import patch
import numpy as np
from pybattle.core import Stop
from eikthyrnir.recovery import FreezeWatch, FreezeRecoveryMixin, PACKAGE, ACTIVITY


def frame(kind, variant=0):
    image = np.full((64, 64, 3), kind, dtype=np.float32)
    image[8, 8] = variant
    return image


class FakeBase:
    def __init__(self):
        self.scr = frame(10)
        self.clock = 30.0
        self.images = []
        self.actions = []
        self.events = []
        self.logs = []
        self.mem = {'full': 2, 'seq_next': 'spd'}
        self.turn_no = 7
        self.wait_calls = 0
        self.stopped = False
        self.foreground = ACTIVITY
        self.pid_reads = 0
        self.changed_pid = False

    def grab(self):
        if self.images: self.scr = self.images.pop(0)
        return self.scr

    def check_stop(self):
        if self.stopped: raise Stop()

    def has_any(self, names):
        state = {20: {'pause_return', 'pause_quit'}, 30: set(), 40: {'victory'},
                 50: {'stage_list'}}.get(int(self.scr[0, 0, 0]), set())
        return bool(state.intersection(names))

    def phase(self): return int(self.scr[0, 0, 0] == 30)
    def result_screen(self): return 'win' if self.scr[0, 0, 0] == 40 else None
    def snap(self, tag): return '/frames/' + tag + '.png'
    def log(self, message): self.logs.append(message)
    def tap(self, x, y, why): self.check_stop(); self.actions.append(('tap', x, y))

    def wait_turn(self, timeout=90):
        self.wait_calls += 1
        self.grab()
        return 'turn' if self.phase() else 'timeout'

    def enter(self, timeout=120):
        self.grab()
        return bool(self.phase())


class Harness(FreezeRecoveryMixin, FakeBase):
    def _command(self, *args):
        self.actions.append(args)
        if args == ('shell', 'pidof', PACKAGE):
            self.pid_reads += 1
            return '222' if self.changed_pid and self.pid_reads > 1 else '111'
        if args[:3] == ('shell', 'dumpsys', 'activity'):
            return 'topResumedActivity=ActivityRecord{' + self.foreground + '}'
        return ''

    def _checked_wait(self, seconds):
        self.check_stop()
        self.clock += seconds

    def _freeze_event(self, event): self.events.append(dict(event))


class RecoveryTests(unittest.TestCase):
    def test_thirty_seconds_of_identical_frames_only(self):
        watch = FreezeWatch()
        self.assertFalse(watch.observe(frame(10), 0))
        self.assertFalse(watch.observe(frame(10), 29))
        self.assertTrue(watch.observe(frame(10), 30))
        self.assertFalse(watch.observe(frame(10, 1), 31))
        self.assertFalse(watch.observe(frame(10, 1), 60))
        self.assertTrue(watch.observe(frame(10, 1), 61))
        self.assertFalse(watch.observe(frame(10, 1), 70, eligible=False))
        self.assertFalse(watch.observe(frame(10, 1), 71))

    def test_recover_same_battle_then_restart_observation_without_losing_memory(self):
        bot = Harness()
        bot.freeze_active = True
        bot.freeze_watch.observe(bot.scr, 0)
        bot.images = [frame(10), frame(20), frame(30, 1), frame(30, 2)]
        with patch('eikthyrnir.recovery.time.monotonic', side_effect=lambda: bot.clock):
            self.assertEqual(bot.wait_turn(), 'turn')
        self.assertEqual(bot.wait_calls, 2)
        self.assertEqual(bot.freeze_recoveries, 1)
        self.assertEqual(bot.mem, {'full': 2, 'seq_next': 'spd'})
        self.assertEqual(bot.turn_no, 7)
        self.assertIn(('shell', 'input', 'keyevent', '3'), bot.actions)
        self.assertIn(('shell', 'am', 'start', '-n', ACTIVITY), bot.actions)
        self.assertEqual([a for a in bot.actions if a[0] == 'tap'], [('tap', 540, 820)])
        self.assertEqual([e['status'] for e in bot.events], ['started', 'recovered'])

    def test_static_menus_are_not_frozen_battles(self):
        bot = Harness()
        bot.freeze_active = True
        bot.freeze_mode = 'enter'
        bot.scr = frame(50)
        bot.freeze_watch.observe(bot.scr, 0)
        with patch('eikthyrnir.recovery.time.monotonic', return_value=100): bot.grab()
        self.assertFalse(bot.actions)

    def test_other_foreground_app_is_not_interrupted(self):
        bot = Harness(); bot.foreground = 'com.android.vending/.Store'
        self.assertFalse(bot._recover_screen())
        self.assertFalse(any(a[:3] == ('shell', 'input', 'keyevent') for a in bot.actions))

    def test_changed_pid_stops_without_new_entry_or_purchase(self):
        bot = Harness(); bot.changed_pid = True
        with self.assertRaises(Stop): bot._recover_screen()
        self.assertFalse([a for a in bot.actions if a[0] == 'tap'])
        self.assertEqual(bot.events[-1]['status'], 'failed')

    def test_two_recoveries_limit_and_user_stop_send_no_home_gesture(self):
        for limited in (True, False):
            bot = Harness()
            bot.freeze_recoveries = 2 if limited else 0
            bot.stopped = not limited
            with self.assertRaises(Stop): bot._recover_screen()
            self.assertFalse(bot.actions)

    def test_never_interrupt_pending_card_decision(self):
        bot = Harness(); bot.freeze_active = True; bot.freeze_mode = None
        bot.freeze_watch.observe(bot.scr, 0)
        with patch('eikthyrnir.recovery.time.monotonic', return_value=30): bot.grab()
        self.assertFalse(bot.actions)
        self.assertEqual(bot.freeze_watch.since, 0)

    def test_recovered_pause_button_without_quit_match_is_not_tapped(self):
        bot = Harness()
        bot.has_any = lambda names: 'pause_return' in names
        self.assertFalse(bot._pause_visible())


if __name__ == '__main__': unittest.main()
