"""Associação de etiquetas e símbolos muito próximos."""
import unittest
from bauen.symbol_text import associate
from bauen.text_validation import deduplicate_labels

class AssociationTests(unittest.TestCase):
    def test_crowded_association(self):
        labels=[dict(x=.1,y=.1,height_pt=5),dict(x=.115,y=.1,height_pt=5)]
        symbols=[dict(x=.101,y=.1),dict(x=.129,y=.1)]
        self.assertEqual([r['outcome'] for r in associate(labels,symbols,1000,1000)],['matched','matched'])
        self.assertEqual(associate(labels[:1],[dict(x=.101,y=.1),dict(x=.102,y=.1)],1000,1000)[0]['outcome'],'ambiguous')
    def test_close_labels(self):
        base=dict(origin='pdf-text',confidence=100,height_pt=5,code='TM1',x=.1,y=.1)
        self.assertEqual(len(deduplicate_labels([base,dict(base,x=.105)],1000,1000)),2)
