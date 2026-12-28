import unittest
from pathlib import Path
from PIL import Image
from pybattle.rewards import quantity_from_pixels

class FarmLootTests(unittest.TestCase):
    def test_real_single_and_double_digit_rewards_stay_distinct(self):
        for qty in (5,15):
            im=Image.open(Path(__file__).parent/('testdata/loot%d.png'%qty))
            self.assertEqual(quantity_from_pixels(im),qty)

if __name__=='__main__':unittest.main()
