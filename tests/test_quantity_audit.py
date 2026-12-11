import unittest
from bauen.quantity_audit import audit_page, quantify

RULES=[dict(pattern='TM#',category_id='TEL',family='RJ45',port_mode='suffix')]
PAGE=dict(width=1000,height=500)

def group(name,*points,evidence='Código e contorno próximo'):
    return dict(name=name,points=points,evidence=evidence)

def mark(x,status='confirmed',category='TEL',code=None):
    return dict(x=x,y=.5,status=status,category_id=category,code=code)

class AuditTest(unittest.TestCase):
    def test_reconciliation(self):
        marks=[mark(.1),mark(.2,'pending'),mark(.3,'rejected'),mark(.8)]
        groups=[group('TM2',(.1,.5),(.2,.5),(.3,.5),(.4,.5),(.8,.5))]
        masks=[dict(x=.75,y=.45,width=.1,height=.1)]
        saved,new,alerts=audit_page(PAGE,groups,marks,RULES,masks)
        q=quantify(saved,new,{'TEL':('Tomada','Telecom')})[0]
        self.assertEqual([len(q[k]) for k in ('confirmed','pending','proposed')],[1,1,1])
        self.assertEqual(q['proposed_ports'],2)
        self.assertEqual(alerts[0]['points'],[(.8,.5)])

    def test_conflicts(self):
        marks=[mark(.1,code='TM1'),mark(.102)]
        groups=[group('TM2',(.1,.5),(.405,.5),(.408,.5),(.6,.5)),
                group('TM1',(.602,.5)),group('TM2',(.8,.5),evidence='Somente código')]
        saved,new,alerts=audit_page(PAGE,groups,marks,RULES,[])
        self.assertFalse(new)
        self.assertEqual(len(saved),2)
        self.assertEqual(len(alerts),5)

    def test_distinct_proven_outlines_within_search_radius(self):
        page = dict(PAGE, associations={
            (.1, .5): dict(label_x=.091, label_y=.5, bbox=[.0985, .497, .1015, .503]),
            (.1035, .5): dict(label_x=.112, label_y=.5, bbox=[.102, .497, .105, .503]),
        })
        groups = [group('TM1', (.1, .5)), group('TM2', (.1035, .5))]
        saved, new, alerts = audit_page(page, groups, [], RULES, [])
        self.assertFalse(alerts)
        self.assertEqual([row['rule']['code'] for row in new], ['TM1', 'TM2'])
        self.assertEqual(quantify(saved, new, {})[0]['proposed_ports'], 3)
        first = dict(mark(.1, code='TM1'), bbox=new[0]['bbox'])
        _, remaining, alerts = audit_page(page, groups, [first], RULES, [])
        self.assertFalse(alerts)
        self.assertEqual([row['rule']['code'] for row in remaining], ['TM2'])
