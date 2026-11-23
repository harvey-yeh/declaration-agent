import copy
import unittest
from engine import RuleError
from cards import describe,natural
from card_controls import controls
from test_engine import game,put,settle


class CQScrollRules(unittest.TestCase):
    def test_scrolls_and_traps_cannot_change_tribe_in_any_zone(self):
        for owner in (0,1):
            for zone in ('hand','grave','back'):
                for base in ('S3','C3','H3','H2','HJ','HQ','HK'):
                    with self.subTest(owner=owner,zone=zone,base=base):
                        g=game();g.revealed=True;source=put(g,0,'CQ');target=put(g,owner,base,zone,ready=True)
                        before=copy.deepcopy(g.players)
                        action=dict(type='play',card=source,target=target,suit='H' if base[0]!='H' else 'S',payment='hp')
                        if owner==1 and zone=='grave':
                            action.pop('target');action.update(target_player=owner,target_zone=zone,name=base)
                        with self.assertRaisesRegex(RuleError,'不能改種族'):g.transact(0,action)
                        self.assertEqual(g.players,before);self.assertFalse(g.cards[target].get('definition'))

    def test_covered_back_and_named_back_never_offer_suit(self):
        g=game();source=put(g,0,'CQ');put(g,1,'S3','back',ready=True)
        plans=controls(g,0,source)['actions']['play']
        back=[p for p in plans if p.get('target_zone')=='back']
        self.assertTrue(back);self.assertTrue(all(not p.get('suit') for p in back))
        for params in (dict(target_player=1,target_zone='back',name='S3'),dict(target_player=1,target_zone='back',blind=True)):
            with self.assertRaisesRegex(RuleError,'不能改種族'):g.transact(0,dict(type='play',card=source,suit='H',payment='hp',**params))

    def test_named_scroll_suit_is_rejected_without_a_hidden_hit(self):
        for name in ('S3','C3','黑三','靈魄合體','H3'):
            g=game();source=put(g,0,'CQ');put(g,1,'H6')
            with self.subTest(name=name),self.assertRaisesRegex(RuleError,'不能改種族'):
                g.transact(0,dict(type='play',card=source,target_player=1,target_zone='hand',name=name,suit='H',payment='hp'))
            self.assertEqual(g.players[0]['hp'],10)

    def test_black_three_still_accepts_category_and_keeps_identity(self):
        for base in ('S3','C3'):
            g=game();source=put(g,0,'CQ');target=put(g,0,base,'back',ready=True)
            plans=[p for p in controls(g,0,source)['actions']['play'] if p.get('target')==target]
            self.assertTrue(plans);self.assertFalse(any(p.get('suit') for p in plans))
            g.transact(0,dict(type='play',card=source,target=target,category='special',payment='hp'));settle(g)
            c=describe(g.cards[target]);self.assertEqual(c['category'],'special');self.assertEqual(c['base'],base)
            self.assertEqual(c['suit'],base[0]);self.assertEqual(c['name'],'靈魄合體')

    def test_monster_tribe_definition_remains_legal(self):
        for owner,zone in ((0,'hand'),(0,'grave'),(0,'front'),(1,'front')):
            g=game();source=put(g,0,'CQ');target=put(g,owner,'C7',zone)
            g.transact(0,dict(type='play',card=source,target=target,suit='H',payment='hp'));settle(g)
            self.assertEqual(g.prop(target)[0],'H');self.assertEqual(g.base(target),'C7')

    def test_legacy_scroll_suit_flag_cannot_display_another_card(self):
        g=game();target=put(g,0,'S3','back',ready=True,definition=dict(suit='H',category='upper',until=g.round,by=0))
        c=g.snapshot(0)['players'][0]['back'][0]
        self.assertEqual(c['id'],target);self.assertEqual(c['base'],'S3');self.assertEqual(c['suit'],'S')
        self.assertEqual(c['name'],'靈魄合體')


if __name__=='__main__':unittest.main()
