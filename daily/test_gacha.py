"""Offline: actual free-choice art, current-screen resume and paid-button exclusion."""
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock,patch
import numpy as np
from PIL import Image
sys.path.insert(0,str(Path(__file__).parent))
from daily_bot import Bot
import vision

class GachaTests(unittest.TestCase):
    def screen(self,name):
        a=np.zeros((1920,1080,3),np.float32)
        a[900:1700]=np.asarray(Image.open(Path(__file__).parent/'testdata'/(name+'.png')))
        return a

    def test_current_custom_banner_and_free_popup(self):
        b=Bot.__new__(Bot);b.v=vision.Vision()
        b.scr=self.screen('gacha_custom_1229')
        self.assertTrue(b.gacha_banner());self.assertTrue(b.has('gacha_freetag'))
        self.assertFalse(b.has('gacha_adfree'))
        b.scr=self.screen('gacha_free_popup_1229')
        self.assertTrue(b.has('gacha_adfree'))
        self.assertFalse(b.has('gacha_custom'))
        # Keep the diamond option intact, erase only the free choice.
        b.scr[1010:1130,170:530]=0
        self.assertFalse(b.has('gacha_adfree'))

    def test_no_free_evidence_never_opens_a_draw(self):
        b=Bot.__new__(Bot);b.grab=Mock();b.has=Mock(return_value=False);b.tap=Mock()
        self.assertEqual(b.gacha_draw(),'nofree');b.tap.assert_not_called()

    def test_existing_free_popup_resumes_two_draws_without_banner_search(self):
        b=Bot.__new__(Bot);b.state={};b.visible='popup';b.actions=[]
        b.grab=Mock();b.check_stop=Mock();b.go_main=Mock();b.snap=Mock()
        def has(name):
            return name in {'popup':('gacha_adfree',),'banner':('gacha_custom','gacha_freetag'),
                            'result':('gacha_back',)}[b.visible]
        def tap(x,y,why=''):
            b.actions.append((x,y))
            if (x,y)==(345,1055):b.visible='result'
            elif (x,y)==(360,1645):b.visible='banner'
            elif (x,y)==(377,1580):b.visible='popup'
        b.has=has;b.tap=tap;b.wait=lambda names,*a,**kw:next((n for n in names if has(n)),None)
        b.done=lambda k,v=True:b.state.update({k:v})
        b.v=Mock()
        with patch('daily_bot.time.sleep'),patch('daily_bot.log'):
            self.assertTrue(b.t_gacha())
        self.assertEqual(b.state['gacha_n'],2)
        self.assertEqual(b.actions[0],(345,1055))
        self.assertEqual(b.actions.count((345,1055)),2)
        self.assertNotIn((730,1055),b.actions)
        self.assertNotIn((1040,830),b.actions)
        self.assertNotIn((620,1870),b.actions)
        b.go_main.assert_called_once_with()

    def test_missing_free_tag_does_not_claim_daily_completion(self):
        b=Bot.__new__(Bot);b.state={};b.grab=Mock();b.check_stop=Mock();b.go_main=Mock()
        b.has=Mock(side_effect=lambda name:name=='gacha_custom');b.gacha_banner=Mock(return_value=True)
        b.wait=Mock(return_value='gacha_custom');b.gacha_draw=Mock(return_value='nofree')
        b.snap=Mock();b.tap=Mock();b.done=Mock()
        with patch('daily_bot.time.sleep'),patch('daily_bot.log'):
            self.assertFalse(b.t_gacha())
        b.done.assert_not_called();self.assertNotIn((377,1580),[x.args[:2] for x in b.tap.call_args_list])

class MissionTests(unittest.TestCase):
    def test_daily_link_not_similar_weekly_link_on_actual_home(self):
        b=Bot.__new__(Bot);b.v=vision.Vision();b.scr=np.zeros((1920,1080,3),np.float32)
        b.scr[300:620,600:1080]=np.asarray(Image.open(Path(__file__).parent/'testdata/mission_home_1230.png'))
        hit=b.mission_link();self.assertIsNotNone(hit)
        self.assertLess(abs(hit[1]-404),6)
        # Preserve weekly lettering, remove only the daily link.
        b.scr[380:428,660:850]=0
        self.assertIsNone(b.mission_link())

    def test_daily_above_weekly_after_sales(self):
        b=Bot.__new__(Bot);b.v=vision.Vision();b.scr=np.zeros((1920,1080,3),np.float32)
        b.scr[300:620,600:1080]=np.asarray(Image.open(Path(__file__).parent/'testdata/mission_home_0101.png'))
        self.assertLess(abs(b.mission_link()[1]-381),6)
        b.scr[350:416,660:850]=0
        self.assertIsNone(b.mission_link())

    def test_missing_link_never_taps_guessed_position(self):
        b=Bot.__new__(Bot);b.grab=Mock();b.has=Mock(return_value=False)
        b.go_main=Mock();b.mission_link=Mock(return_value=None);b.snap=Mock();b.tap=Mock()
        with patch('daily_bot.log'):self.assertFalse(b.open_mission())
        b.tap.assert_not_called()

    def test_retry_needs_confirmed_mission_destination(self):
        b=Bot.__new__(Bot);b.grab=Mock();b.has=Mock(return_value=False)
        b.go_main=Mock();b.mission_link=Mock(return_value=(755,404,.99));b.snap=Mock();b.tap=Mock()
        b.wait=Mock(side_effect=[None,'mission'])
        self.assertTrue(b.open_mission());self.assertEqual(b.tap.call_count,2)

if __name__=='__main__':unittest.main()
