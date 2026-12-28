"""Regression cases from the Dec 28 batch; no ADB or live game."""
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
import numpy as np
from PIL import Image
from bot import Eik
from test_recovery import Harness, frame
from eikthyrnir.recovery import HostClock, HostResumed, keep_awake
from eikthyrnir.signal_vision import strength_immunity, _IMMUNITY
from pybattle.core import Stop


class HardeningTests(unittest.TestCase):
    def test_all_six_loss_entry_huds_keep_immunity_even_with_red_template_missing(self):
        for path in sorted((Path(__file__).parent / 'testdata').glob('entry_*.png')):
            with self.subTest(path=path.name):
                image = np.zeros((960,540,3),np.uint8)
                image[:44,90:360] = np.asarray(Image.open(path))
                image = image.repeat(2,0).repeat(2,1).astype(np.float32)
                self.assertIs(strength_immunity(image), True)
                # Root failure: a missed STR template must not become removal.
                with patch.dict(_IMMUNITY, {'str': np.zeros((17,17,3))}):
                    self.assertIs(strength_immunity(image), True)

    def test_one_non_red_immunity_is_not_removal_proof(self):
        image = np.zeros((1920,1080,3), np.uint8)
        tpl = _IMMUNITY['spd'].astype(np.uint8).repeat(2,0).repeat(2,1)
        image[40:74,200:234] = tpl
        self.assertIsNone(strength_immunity(image))

    def test_host_clock_detects_sleep_and_scheduler_gap_without_normal_false_alarm(self):
        clock = HostClock()
        self.assertFalse(clock.observe(100,10))
        self.assertFalse(clock.observe(102,12))
        self.assertTrue(clock.observe(1102,13))
        self.assertFalse(clock.observe(1103,14))
        self.assertTrue(clock.observe(1140,51))

    def test_resume_restarts_wait_without_home_or_card_input_and_keeps_battle(self):
        bot = Harness(); bot.freeze_active = True
        bot.host_clock.previous = (100,10)
        bot.images = [frame(10),frame(30)]
        bot._wait_for_open_lid = Mock()
        with patch('eikthyrnir.recovery.time.time',return_value=1100), patch('eikthyrnir.recovery.time.monotonic',return_value=11):
            self.assertEqual(bot.wait_turn(),'turn')
        self.assertEqual(bot.wait_calls,2)
        self.assertEqual(bot.mem,{'full':2,'seq_next':'spd'})
        self.assertEqual(bot.turn_no,7)
        self.assertEqual(bot.events[-1]['status'],'host_resumed')
        self.assertFalse([a for a in bot.actions if a[0] == 'tap' or a[:3] == ('shell','input','keyevent')])

    def test_changed_game_pid_on_host_resume_stops(self):
        bot = Harness(); bot.freeze_active = True
        bot.host_clock.previous = (100,10); bot.host_pid = 'old'
        bot._wait_for_open_lid = Mock()
        with patch('eikthyrnir.recovery.time.time',return_value=1100), patch('eikthyrnir.recovery.time.monotonic',return_value=11):
            with self.assertRaises(Stop): bot.wait_turn()
        self.assertFalse([a for a in bot.actions if a[0]=='tap'])

    def test_lid_darkwake_waits_until_open(self):
        bot=Harness()
        bot._checked_wait=Mock()
        with patch('eikthyrnir.recovery.sys.platform','darwin'), patch('eikthyrnir.recovery.subprocess.run', side_effect=[Mock(stdout='"AppleClamshellState" = Yes'),Mock(stdout='"AppleClamshellState" = No')]):
            bot._wait_for_open_lid()
        bot._checked_wait.assert_called_once_with(2)
        self.assertFalse(bot.actions)

    def test_resume_during_strategy_discards_pending_decisions(self):
        bot=Eik.__new__(Eik); bot.log=Mock()
        bot._turn=Mock(side_effect=HostResumed)
        bot.turn(4)
        bot._turn.assert_called_once_with(4)
        bot.log.assert_called_once()

    def test_idle_sleep_assertion_released_on_error(self):
        process=Mock()
        with patch('eikthyrnir.recovery.sys.platform','darwin'),patch('eikthyrnir.recovery.subprocess.Popen',return_value=process) as launch:
            with self.assertRaises(ValueError):
                with keep_awake(): raise ValueError('test')
        self.assertEqual(launch.call_args.args[0][:2],['/usr/bin/caffeinate','-i'])
        process.terminate.assert_called_once();process.wait.assert_called_once_with(timeout=3)

if __name__=='__main__': unittest.main()
