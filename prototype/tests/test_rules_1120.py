import time
import unittest
from unittest.mock import patch
from engine import RuleError
from card_controls import controls
from test_engine import game,put,settle


class Rules1120(unittest.TestCase):
    def test_optional_domain_blast_does_not_kill_owner_if_hp_changes_before_resolution(self):
        g=game();g.players[0]['hp']=3
        domain=put(g,0,'HQ','back',ready=True);god=put(g,0,'H2')
        target=put(g,1,'H6','front');other=put(g,1,'H7','front')
        g.transact(0,dict(type='play',card=domain,blast=target))
        g.transact(0,dict(type='play',card=god,target=other))
        self.assertEqual(g.players[0]['hp'],1)
        settle(g)
        self.assertEqual(g.players[0]['hp'],1);self.assertTrue(g.source_live(domain))
        self.assertEqual(g.locate(target)[1],'front');self.assertFalse(any(f['kind']=='domain_blast' for f in g.stack))

    def test_opening_draw_finishes_before_response_window(self):
        g=game();g.players[1]['damage']=2;before=len(g.players[1]['hand'])
        g.begin_turn(1)
        self.assertEqual(len(g.players[1]['hand']),before+3)
        self.assertTrue(g.stack[-1]['kind']=='added' and g.stack[-1]['turn_opening'])
        self.assertFalse(any(f['kind']=='draw' for f in g.stack))

    def test_damage_draw_ban_is_announced_before_end_and_keeps_normal_draw(self):
        g=game();g.players[1]['damage']=3;god=put(g,0,'H2')
        g.transact(0,dict(type='play',card=god,mode='damage_draw'));settle(g)
        before=len(g.players[1]['hand']);g.transact(0,dict(type='end'));settle(g)
        self.assertEqual(len(g.players[1]['hand']),before+1)
        self.assertEqual(g.players[1]['damage'],0)
        self.assertFalse(any(e['kind']=='damage_draw_ban' for e in g.effects))

    def test_damage_ban_cannot_empty_activate_or_declare_on_enemy_turn(self):
        g=game();god=put(g,0,'H2')
        with self.assertRaises(RuleError):g.transact(0,dict(type='play',card=god,mode='damage_draw'))
        g.players[1]['damage']=1;g.turn=1
        with self.assertRaises(RuleError):g.transact(0,dict(type='play',card=god,mode='damage_draw'))

    def test_regular_spell_draw_uses_regular_timing(self):
        g=game();draw=put(g,0,'H3');put(g,0,'CQ');put(g,1,'H6','front')
        g.transact(0,dict(type='play',card=draw));g.timer(g.stack[-1]['deadline']+.001)
        self.assertEqual(g.stack[-1]['kind'],'draw');self.assertEqual(g.stack[-1]['speed'],2)

    def test_paused_recovery_keeps_window_for_new_higher_speed_options(self):
        g=game();ck=put(g,0,'CK');recover=put(g,0,'S2');definition=put(g,0,'CQ');revive=put(g,0,'H4','grave')
        costs=[put(g,0,b) for b in ('H6','D6')]
        g.transact(0,dict(type='play',card=ck));g.transact(0,dict(type='start_operation'))
        g.transact(0,dict(type='play',card=recover,cost=costs,target=revive));self.assertIn(revive,g.players[0]['hand'])
        self.assertEqual(g.stack[-1]['kind'],'added')
        g.transact(0,dict(type='play',card=definition,target=revive,category='special',payment='hand'))
        self.assertEqual(g.stack[-1]['base'],'CQ')

    def test_both_passes_finish_current_window_without_wait(self):
        g=game();draw=put(g,0,'H3');g.transact(0,dict(type='play',card=draw))
        frame=g.stack[-1]['id'];g.transact(0,dict(type='pass'));g.transact(1,dict(type='pass'))
        self.assertIsNone(g.frame(frame))

    def test_cq_named_back_row_is_legal_and_reveals_grave_temporarily(self):
        g=game();definition=put(g,0,'CQ');target=put(g,1,'HJ','back',ready=True);put(g,1,'H6','grave')
        plans=controls(g,0,definition)['actions']['play']
        self.assertTrue(any(p.get('target_zone')=='back' and p.get('_blind') for p in plans))
        self.assertIsNone(g.snapshot(0)['players'][1]['grave'])
        g.transact(0,dict(type='play',card=definition,target_player=1,target_zone='back',name='HJ',category='spell'))
        settle(g);self.assertEqual(g.cat(target),'spell');self.assertIsNotNone(g.snapshot(0)['players'][1]['grave'])
        with patch('engine.time.time',return_value=time.time()+16):self.assertIsNone(g.snapshot(0)['players'][1]['grave'])

    def test_definition_hand_payment_keeps_only_protected_card(self):
        g=game();definition=put(g,0,'CQ');target=put(g,0,'H4');others=[put(g,0,b) for b in ('H6','D6')]
        g.transact(0,dict(type='play',card=definition,target=target,category='special',payment='hand'))
        self.assertEqual(g.players[0]['hand'],[target]);self.assertTrue(all(g.locate(u)[1]=='grave' for u in others))

    def test_blank_ten_cannot_attack(self):
        g=game();target=put(g,0,'H4','front',definition=dict(category='monster',until=g.round,by=0))
        with self.assertRaises(RuleError):g.transact(0,dict(type='attack',card=target))
        self.assertFalse(controls(g,0,target)['actions'].get('attack'))

    def test_one_card_nine_can_choose_normal_or_special(self):
        g=game();nine=put(g,0,'C9');tribute=put(g,0,'H6','front')
        plans=controls(g,0,nine)['actions']['summon'];self.assertEqual({p['mode'] for p in plans},{'normal','special'})
        g.transact(0,dict(type='summon',card=nine,mode='normal',materials=[tribute]));settle(g)
        self.assertTrue(g.players[0]['normal']);self.assertEqual(g.locate(tribute)[1],'grave')

    def test_domain_does_not_block_d2_low_monsters(self):
        g=game();ritual=put(g,0,'D2');put(g,1,'HQ','back',active=True,ready=True)
        plans=controls(g,0,ritual)['actions']['play'];self.assertTrue(any(p.get('mode')=='deck' for p in plans))
        g.transact(0,dict(type='play',card=ritual,mode='deck',result='D6'));settle(g)
        self.assertTrue(any(g.base(u)=='D6' for u in g.players[0]['front']))

    def test_existing_domain_blocks_empty_steal_of_nine(self):
        g=game();steal=put(g,0,'S4');target=put(g,1,'C9','front');put(g,1,'HQ','back',active=True,ready=True)
        with self.assertRaises(RuleError):g.transact(0,dict(type='play',card=steal,target=target))
        self.assertIn(steal,g.players[0]['hand']);self.assertEqual(g.players[0]['hp'],10)

    def test_virtual_scroll_can_be_abandoned_except_active_equipment(self):
        g=game();scroll=g.add_card(0,'H3',virtual=True,copy=True);g.players[0]['hand'].append(scroll)
        g.transact(0,dict(type='discard_equip',card=scroll,mode='copy'));self.assertEqual(g.locate(scroll)[1],'exile')
        shield=g.add_card(0,'SJ',virtual=True,copy=True,active=True);g.players[0]['back'].append(shield)
        with self.assertRaises(RuleError):g.transact(0,dict(type='discard_equip',card=shield,mode='copy'))

    def test_shield_cannot_refresh_on_its_activation_turn(self):
        g=game();one=put(g,0,'SJ');two=put(g,0,'CJ');g.transact(0,dict(type='play',card=one));settle(g)
        with self.assertRaises(RuleError):g.transact(0,dict(type='play',card=two))
        g.round+=2;g.transact(0,dict(type='play',card=two));settle(g)
        self.assertEqual(g.locate(one)[1],'grave');self.assertTrue(g.source_live(two))

    def test_revival_declaration_reveals_own_grave_target(self):
        g=game();revive=put(g,0,'H4');target=put(g,0,'C9','grave')
        g.transact(0,dict(type='play',card=revive,target=target))
        refs=g.snapshot(1)['stack'][-1]['effect_targets'];self.assertTrue(any(r.get('base')=='C9' for r in refs))

    def test_cannot_pay_last_hp(self):
        g=game();g.players[0]['hp']=2;skip=put(g,0,'SK')
        with self.assertRaises(RuleError):g.transact(0,dict(type='play',card=skip))
        self.assertFalse(controls(g,0,skip)['actions'].get('play'))

    def test_common_name_matches_both_equivalent_cards(self):
        g=game();target=put(g,1,'D5','grave')
        self.assertEqual(g.lookup_target(0,dict(target_player=1,target_zone='grave',name='H5'))[0],target)

    def test_finished_game_shows_remaining_deck_only_after_end(self):
        g=game();self.assertNotIn('deck_cards',g.snapshot(0)['players'][1]);g.winner=0
        self.assertEqual(len(g.snapshot(0)['players'][1]['deck_cards']),len(g.players[1]['deck']))

    def test_emergency_card_gives_opponent_one_draw(self):
        g=game();put(g,0,'H2');before=len(g.players[1]['hand']);g.offer_emergency(0)
        self.assertEqual(g.prompt['context']['kind'],'emergency')
        q=g.prompt;g.transact(0,dict(type='choose',prompt=q['id'],values=[q['options'][0]['value']]));settle(g)
        self.assertEqual(len(g.players[1]['hand']),before+1)
        self.assertTrue(any(g.base(u)=='C8' for u in g.players[0]['hand']))


if __name__=='__main__':unittest.main()
