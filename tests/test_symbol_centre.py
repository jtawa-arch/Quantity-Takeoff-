import math
import unittest
import fitz
from bauen.reading_agents import exclusive_pairs
from bauen.stroke_codes import rounded_symbols


class CentreTests(unittest.TestCase):
    def test_rotated_corners_and_distinct_neighbours(self):
        for angle in (0,12,38,90):
            a=math.radians(angle)
            corners=[]
            for x,y in ((-3,-3),(3,-3),(-3,3),(3,3)):
                u=80+x*math.cos(a)-y*math.sin(a)
                v=70+x*math.sin(a)+y*math.cos(a)
                corners.append((u,v,fitz.Rect(u-.7,v-.7,u+.7,v+.7)))
            centres=list(rounded_symbols(corners,4.5))
            self.assertTrue(centres)
            self.assertTrue(all(math.hypot(x-80,y-70)<.001 for x,y,_ in centres))
            self.assertFalse(list(rounded_symbols(corners[:3],4.5)))

    def test_distinguish_forced_from_tied_matches(self):
        def solve(*options):
            return exclusive_pairs([(None,None,opt) for opt in options])
        self.assertEqual(solve([0],[0,1]),{0:0,1:1})
        self.assertEqual(solve([0,1],[0,1]),{})
        self.assertEqual(solve([0],[0]),{})
