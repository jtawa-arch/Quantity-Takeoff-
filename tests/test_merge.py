import unittest
from bauen.match_merge import merge_new_matches

class MatchMergeTest(unittest.TestCase):
    def setUp(self):
        self.W=4419;self.H=2384
        self.box={'width':17/self.W,'height':17/self.H}
    def mark(self,x,y,score=.94):
        return {'x':x/self.W,'y':y/self.H,'score':score}
    def test_close_but_distinct_devices_are_kept(self):
        # Old relative tolerance swallowed these (13pt x gap < 0.004 * 4419).
        found,duplicates=merge_new_matches([self.mark(100,100),self.mark(113,100)],[],[],
                                             self.W,self.H,self.box)
        self.assertEqual(len(found),2)
        self.assertEqual(duplicates,0)
    def test_repeated_selection_adds_only_unseen_devices(self):
        old=[self.mark(100,100)]
        found,duplicates=merge_new_matches([self.mark(101,99),self.mark(150,100)],old,[],
                                             self.W,self.H,self.box)
        self.assertEqual(len(found),1)
        self.assertAlmostEqual(found[0]['x']*self.W,150)
        self.assertEqual(duplicates,1)
    def test_rejections_and_manual_marks_do_not_reappear(self):
        rejected=[self.mark(100,100)]
        manual=[self.mark(200,200)]
        found,duplicates=merge_new_matches([self.mark(100,100),self.mark(201,200),
                                             self.mark(300,300)],rejected,manual,
                                             self.W,self.H,self.box)
        self.assertEqual(len(found),1)
        self.assertEqual(duplicates,2)

if __name__=='__main__':unittest.main()
