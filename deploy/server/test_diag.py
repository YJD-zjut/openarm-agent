import unittest
from egl import validate
from pixels import score, np


class Tests(unittest.TestCase):
    def test_cards(self):
        for i in range(4):
            bus=f"00000000:0{i}:00.0"
            validate(str(i),i,{i:0},1,bus,bus[4:])
            for m,n,p in [({},1,bus),({i:0},2,bus),({i:0},1,"0000:aa:00.0"),
                          ({i:1},1,bus),({i:0,9:0},1,bus)]:
                with self.assertRaises(RuntimeError):
                    validate(str(i),i,m,n,bus,p)

    def test_pixels(self):
        a=np.zeros((32,32,3))
        b=a.copy()
        b[12,15,1]=255
        self.assertEqual(score(a,a)["ssim"],1)
        r=score(a,b)
        self.assertEqual(r["bbox"],[15,12,15,12])
        self.assertLess(r["ssim"],1)


if __name__=="__main__":
    unittest.main()
