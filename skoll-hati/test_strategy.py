"""No game/ADB: preserve cleanse, sequence cleanse/Thunderclap and changed team."""
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import Mock,patch
import numpy as np
from PIL import Image

HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('skoll_strategy',HERE/'bot.py')
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
Skoll=module.Skoll

class StrategyTests(unittest.TestCase):
    def bot(self):
        b=Skoll.__new__(Skoll);b.mem={};b.snap=Mock();b.log=Mock();b.play=Mock(return_value=True)
        return b

    def test_last_cleanse_and_gold_donar_survive_phase_one_and_two(self):
        for phase in (1,2,3):
            b=self.bot();h=[(0,'nas2',3),(1,'donar2',3),(2,'ult_nas','U'),(3,'roxy1',1)]
            self.assertEqual(b.protected(h,phase,False),{0,1,2})
            self.assertEqual(b.pick(h,phase,False,True),(3,'roxy1',1))
            self.assertIsNone(b.pick(h[:3],phase,False,True))

    def test_duplicate_heal_and_donar_may_be_used_without_spending_reserved_copy(self):
        b=self.bot();h=[(0,'nas2',3),(1,'nas2',1),(2,'donar2',3),(3,'donar2',2)]
        self.assertEqual(b.protected(h,2,False),{0,2})
        self.assertEqual({c[0] for c in b.candidates(h,2,False)},{1,3})

    def test_mael_gauge_reduction_never_delays_phase_three_unlock(self):
        b=self.bot()
        self.assertIsNone(b.pick([(0,'mael1',3),(1,'donar2',3)],3,False,True))
        self.assertEqual(b.pick([(0,'mael1',3)],3,True,True),(0,'mael1',3))

    def test_ultimate_cleanse_is_preferred_but_disabled_ultimate_is_not_selected(self):
        b=self.bot();h=[(0,'nas2',2),(1,'ult_nas','U')]
        self.assertEqual(b.cleanse_card(h),(1,'ult_nas','U'))
        h[1]=(1,'ult_nas','u')
        self.assertEqual(b.cleanse_card(h),(0,'nas2',2))

    def test_same_turn_cleanse_then_thunderclap(self):
        b=self.bot();h=[(0,'nas2',2),(1,'donar2',3)]
        self.assertTrue(b.unlock_step(h,[3,5]))
        self.assertTrue(b.mem['cleanse_queued']);self.assertNotIn('lifted',b.mem)
        self.assertTrue(b.unlock_step([(1,'donar2',3)],[3,5]))
        self.assertTrue(b.mem['lifted'])
        self.assertEqual([c.args[0] for c in b.play.call_args_list],[0,1])

    def test_failed_cleanse_or_thunderclap_never_marks_unlock(self):
        b=self.bot();b.play.return_value=False
        self.assertFalse(b.unlock_step([(0,'nas2',3),(1,'donar2',3)],[3,4]))
        self.assertNotIn('cleanse_queued',b.mem);self.assertNotIn('lifted',b.mem)
        b.mem['cleanse_queued']=True
        self.assertFalse(b.unlock_step([(1,'donar2',3)],[3,4]))
        self.assertNotIn('lifted',b.mem)

    def test_unknown_or_low_gauge_does_not_spend_cleanse(self):
        for gauges in ([None,3],[2,7],[7,0]):
            b=self.bot();self.assertFalse(b.unlock_step([(0,'nas2',3),(1,'donar2',3)],gauges))
            b.play.assert_not_called()

    def test_grey_donar_allows_cleanse_but_cannot_fake_gold_unlock(self):
        b=self.bot();self.assertTrue(b.unlock_step([(0,'nas2',3),(1,'donar2',0)],[3,3]))
        self.assertFalse(b.unlock_step([(1,'donar2',0)],[3,3]));self.assertNotIn('lifted',b.mem)

    def test_unknown_cards_and_damage_ults_are_not_fallback_before_unlock(self):
        b=self.bot();h=[(0,'?',3),(1,'ult','U'),(2,'donar2',3),(3,'nas2',1)]
        self.assertIsNone(b.pick(h,3,False,False))

    def test_actual_attack_sealed_gold_and_support_ultimate_are_identified(self):
        b=Skoll(str(HERE));b.scr=np.zeros((1920,1080,3),np.float32)
        b.scr[1630:1900]=np.asarray(Image.open(HERE/'testdata/blocked_donar_hand.png'))
        h=b.hand()
        self.assertIn((6,'donar2',3),h);self.assertIn(6,b.blocked_donar)
        self.assertIn((2,'ult_nas','U'),h);self.assertIn((1,'ult_duo','U'),h)
        self.assertEqual(b.cleanse_card(h),(2,'ult_nas','U'))

    def test_real_cracked_gold_after_heal_and_empty_left_slots(self):
        b=Skoll(str(HERE));b.scr=np.zeros((1920,1080,3),np.float32)
        for file,pos,empty in [('sealed_donar_heal_hand',6,{0}),('cracked_donar_hand',7,{0,1})]:
            b.scr[1630:1900]=np.asarray(Image.open(HERE/'testdata'/(file+'.png')))
            h=b.hand()
            self.assertIn((pos,'donar2',3),h)
            self.assertTrue(empty.isdisjoint(c[0] for c in h))
        b.mem['cleanse_queued']=True;b.mem['thunderclap_pending']=True
        b.play=Mock(return_value=True);b.snap=Mock()
        self.assertTrue(b.unlock_step(h,[3,5]))
        b.play.assert_called_once_with(7,'3성 천벌 강타 → 정화 뒤 두 적 게이지 3칸 감소')
        self.assertNotIn('thunderclap_pending',b.mem)

    def test_move_skips_empty_left_and_pending_unlock_never_swipes(self):
        b=Skoll(str(HERE));b.scr=np.zeros((1920,1080,3),np.float32)
        b.scr[1630:1900]=np.asarray(Image.open(HERE/'testdata/cracked_donar_hand.png'))
        b.grab=Mock();b.slots=Mock(return_value='ceee');b.my_turn=Mock(return_value=True)
        b.check_stop=Mock();b.log=Mock()
        with patch.object(module,'adb') as adb,patch.object(module.time,'sleep'):
            b.move()
            args=adb.call_args.args
            self.assertEqual((args[3],args[5]),(str(module.HAND_X[2]),str(module.HAND_X[3])))
            adb.reset_mock();b.mem['thunderclap_pending']=True
            self.assertFalse(b.move());adb.assert_not_called()

    def test_pending_unlock_cannot_fall_through_to_moves_or_slot_closing(self):
        b=self.bot();b.mem={'thunderclap_pending':True,'g_turn':[3,4],'cleanse_queued':True}
        b.grab=Mock();b.my_turn=Mock(return_value=True);b.phase=Mock(return_value=3)
        b.slots=Mock(return_value='ceee');b.hand=Mock(return_value=[])
        b.pick=Mock();b.move=Mock();b.tap=Mock()
        with patch.object(module.time,'sleep'):
            with self.assertRaises(module.Stop):b.turn(3)
        b.pick.assert_not_called();b.move.assert_not_called();b.tap.assert_not_called()
        for recovery in (b.fill_rest,b.unstick):
            with self.assertRaises(module.Stop):recovery()
        b.tap.assert_not_called()

    def test_attack_sealed_gold_requires_queued_cleanse_before_selection(self):
        b=self.bot();b.blocked_donar={1}
        self.assertFalse(b.unlock_step([(1,'donar2',3)],[3,3]));b.play.assert_not_called()
        self.assertTrue(b.unlock_step([(0,'nas2',2),(1,'donar2',3)],[3,3]))
        self.assertTrue(b.unlock_step([(1,'donar2',3)],[3,3]))
        self.assertEqual([x.args[0] for x in b.play.call_args_list],[0,1])

    def test_duo_aoe_ultimate_is_prioritized_after_unlock(self):
        b=self.bot();h=[(0,'ult_donar','U'),(1,'ult_roxy','U'),(2,'ult_duo','U')]
        self.assertEqual(b.pick(h,3,True,True),(2,'ult_duo','U'))

    def test_real_blue_mael_ability_and_disabled_colour(self):
        b=Skoll(str(HERE));b.scr=np.zeros((1920,1080,3),np.float32)
        b.scr[1240:1380,440:700]=np.asarray(Image.open(HERE/'testdata/mael_ability.png'))
        hit=b.ability();self.assertIsNotNone(hit)
        self.assertLess(abs(hit[0]-540),6);self.assertLess(abs(hit[1]-1310),6)
        b.scr*=.25
        self.assertIsNone(b.ability())

    def test_real_new_team_cards_in_both_forms(self):
        b=Skoll(str(HERE))
        for file,expected in [('mael_hand',('mael1','mael2')),('escanor_hand',('escanor1','escanor2'))]:
            b.scr=np.zeros((1920,1080,3),np.float32)
            b.scr[1630:1900]=np.asarray(Image.open(HERE/'testdata'/(file+'.png')))
            names=[c[1] for c in b.hand()]
            for name in expected:self.assertIn(name,names)
            if file == 'mael_hand': self.assertIn((1,'donar2',2),b.hand())

if __name__=='__main__':unittest.main()
