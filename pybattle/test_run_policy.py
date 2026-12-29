"""Offline checks: per-boss loss limits must preserve bounded attempts."""
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import Mock
from pybattle.core import Bot

ROOT=Path(__file__).resolve().parents[1]
def boss_class(folder,name):
    spec=importlib.util.spec_from_file_location('policy_'+folder,ROOT/folder/'bot.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return getattr(module,name)

class RunPolicyTests(unittest.TestCase):
    def fake(self,cls=Bot,streak=0,result='lose'):
        b=cls.__new__(cls)
        for name in ('log','snap','capture_rewards','record'):setattr(b,name,Mock())
        b.initial_streak=Mock(return_value=streak);b.enter=Mock(return_value=True)
        b.battle=Mock(return_value=result);b.after=Mock(return_value=True)
        return b

    def test_other_bots_keep_three_loss_stop(self):
        b=self.fake();self.assertEqual(b.run(10),(0,3));self.assertEqual(b.battle.call_count,3)
        b=self.fake(streak=3);self.assertEqual(b.run(10),(0,0));b.enter.assert_not_called()

    def test_only_skoll_and_hraes_continue_to_requested_attempts(self):
        for folder,name in [('skoll-hati','Skoll'),('hraesvelgr','Hraes')]:
            b=self.fake(boss_class(folder,name),streak=3)
            self.assertIsNone(b.STOP_AFTER_LOSSES)
            self.assertEqual(b.run(7),(0,7));self.assertEqual(b.record.call_count,7)

    def test_failed_recovery_still_stops_without_looping(self):
        b=self.fake(boss_class('hraesvelgr','Hraes'),result='stuck')
        self.assertEqual(b.run(100),(0,1));self.assertEqual(b.battle.call_count,1)
        b=self.fake(boss_class('skoll-hati','Skoll'));b.after.return_value=False
        self.assertEqual(b.run(100),(0,1))

if __name__=='__main__':unittest.main()
