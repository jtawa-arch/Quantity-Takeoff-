import unittest
from bauen.ocr_priority import prioritized_windows

class PriorityTests(unittest.TestCase):
    def test_balanced_and_complete(self):
        windows=[(i*5,0,4,2) for i in range(60)]+[(100,100,12,5),(200,200,12,5)]
        outlines=[(106,112,8,8),(206,212,8,8)]
        result=list(prioritized_windows(windows,outlines,1,400,400))
        self.assertEqual(set(result),set(windows))
        self.assertIn((100,100,12,5),result[:3])
        self.assertIn((200,200,12,5),result[:3])
        self.assertEqual(result,list(prioritized_windows(reversed(windows),outlines,1,400,400)))
    def test_rotated_coordinates(self):
        windows=[(20,80,10,4),(5,5,10,4)]
        self.assertEqual(list(prioritized_windows(windows,[(28,25,8,8)],1,120,100,1))[0],windows[0])
    def test_no_outlines(self):
        windows=[(0,0,4,2),(100,100,4,2)]
        self.assertEqual(set(prioritized_windows(windows,[],1,200,200)),set(windows))
