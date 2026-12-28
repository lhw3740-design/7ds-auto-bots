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

if __name__=='__main__':unittest.main()
