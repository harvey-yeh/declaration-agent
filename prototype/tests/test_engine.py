import copy
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from engine import Game,RuleError

def game():
    g=Game(29);g.add_player('甲','a');g.add_player('乙','b');g.stack=[];g.prompt=None;g.round=2
    for i,p in enumerate(g.players):
        for uid in list(p['hand']):g.move(uid,i,'deck')
    return g

def put(g,i,base,zone='hand',**extra):
    uid=next((u for u,c in g.cards.items() if c['owner']==i and c['base']==base and g.locate(u)[1]!='exile'),None)
    if uid is None:uid=g.add_card(i,base,virtual=True)
    g.move(uid,i,zone);g.cards[uid].update(extra);return uid

def settle(g,choices=None):
    for _ in range(100):
        if g.winner is not None:return
        if g.prompt:
            q=g.prompt
            values=(choices(g,q) if choices else None)
            if values is None:values=[o['value'] for o in q['options'][:q['minimum']]]
            g.transact(q['actor'],dict(type='choose',prompt=q['id'],values=values));continue
        if not g.stack:return
        g.timer(g.stack[-1]['deadline']+.001)
    raise AssertionError('stack failed to settle')

class EngineTests(unittest.TestCase):
    def test_catalog_all_52_enabled(self):
        g=game();self.assertEqual(len(g.cards),104)
        from cards import NAMES,TEXT
        self.assertEqual(set(NAMES),set(TEXT))
        self.assertEqual(len(g.players[0]['reserve']),5)

    def test_hidden_information_and_transaction(self):
        g=game();secret=put(g,1,'H2');put(g,1,'H4','grave')
        v=g.snapshot(0);self.assertIsNone(v['players'][1]['hand']);self.assertIsNone(v['players'][1]['grave'])
        before=copy.deepcopy(g.__dict__)
        with self.assertRaises(RuleError):g.transact(0,dict(type='play',card=secret))
        # RNG equality uses state, rather than Random object identity.
        self.assertEqual(g.cards,before['cards']);self.assertEqual(g.players,before['players'])

    def test_normal_tribute_attack_damage(self):
        g=game();u=put(g,0,'S6');g.transact(0,dict(type='summon',card=u));settle(g)
        self.assertTrue(g.players[0]['normal'])
        g.transact(0,dict(type='attack',card=u));self.assertEqual(g.players[1]['hp'],10)
        settle(g);self.assertEqual(g.players[1]['hp'],9)
        g.transact(0,dict(type='end'));settle(g)
        self.assertEqual(len(g.players[1]['hand']),2)

    def test_special_summon_and_domain(self):
        g=game();u=put(g,0,'C9');domain=put(g,1,'HQ','back',active=True,ready=True)
        g.transact(0,dict(type='summon',card=u));settle(g)
        self.assertIn(u,g.players[0]['hand']);self.assertFalse(g.players[0]['normal'])

    def test_attack_change_does_not_consume(self):
        g=game();a=put(g,0,'S8','front');t=put(g,1,'H6','front');eq=put(g,1,'H5',definition=dict(by=1,category='special',suit='H',until=2))
        g.transact(0,dict(type='attack',card=a,target=t))
        g.transact(1,dict(type='play',card=eq,target=t,mode='shield'));settle(g)
        self.assertIn(a,g.players[0]['front']);self.assertIn(t,g.players[1]['front']);self.assertEqual(g.cards[a]['used'],0)

    def test_hj_and_c6(self):
        for base in ('HJ','C6'):
            g=game();a=put(g,0,'S6','front');u=put(g,1,base,'back' if base=='HJ' else 'hand',ready=True)
            g.transact(0,dict(type='attack',card=a));g.transact(1,dict(type='play',card=u));settle(g)
            self.assertEqual(g.players[1]['hp'],10);self.assertTrue(g.blocked(0))
            if base=='HJ':self.assertIn(a,g.players[0]['grave'])

    def test_ha_h3_ca_ck(self):
        g=game();u=put(g,0,'HA');cost=put(g,0,'S6');g.transact(0,dict(type='play',card=u,cost=[cost]));settle(g)
        self.assertEqual(g.players[0]['hp'],11);self.assertEqual(len(g.players[1]['hand']),1)
        h3=put(g,0,'H3');g.transact(0,dict(type='play',card=h3));settle(g);self.assertEqual(len(g.players[0]['hand']),2)
        g=game();ca=put(g,0,'CA');g.transact(0,dict(type='play',card=ca));settle(g)
        self.assertEqual([len(p['hand']) for p in g.players],[4,4])
        ck=put(g,0,'CK');g.transact(0,dict(type='play',card=ck));settle(g)
        self.assertEqual([len(p['hand']) for p in g.players],[4,4])

    def test_simultaneous_exhaustion(self):
        for base in ('CA','CK'):
            g=game();u=put(g,0,base)
            if base=='CK':put(g,0,'S6');put(g,1,'S6')
            for p in g.players:
                p['exile']+=p['deck'];p['deck']=[]
            g.transact(0,dict(type='play',card=u));settle(g);self.assertEqual(g.winner,'draw')

    def test_da_and_d3_choice(self):
        g=game();u=put(g,0,'DA');mats=[put(g,0,b,'front') for b in ('S6','S7')]
        g.transact(0,dict(type='play',card=u,materials=mats));settle(g);self.assertEqual(g.players[0]['hp'],11)
        u=put(g,0,'D3');g.transact(0,dict(type='play',card=u));settle(g);self.assertEqual(len(g.players[0]['hand']),1)

    def test_recovery_own_and_enemy_blind(self):
        for base in ('S2','C2','H4','D4'):
            g=game();u=put(g,0,base);target=put(g,1,'S3' if base in ('S2','C2') else 'S8','grave')
            costs=[put(g,0,'S6'),put(g,0,'S7')] if base in ('S2','C2') else []
            g.transact(0,dict(type='play',card=u,target_player=1,target_zone='grave',name=g.base(target),cost=costs));settle(g)
            self.assertIn(target,g.players[0]['front' if base=='H4' else 'hand'])

    def test_counter_chain(self):
        g=game();u=put(g,0,'H3');seal=put(g,1,'HK','back',ready=True);divine=put(g,0,'H2')
        g.transact(0,dict(type='play',card=u));frame=g.stack[-1]['id']
        g.transact(1,dict(type='play',card=seal,frame=frame));sealframe=g.stack[-1]['id']
        g.transact(0,dict(type='play',card=divine,frame=sealframe));settle(g)
        self.assertEqual(len(g.players[0]['hand']),2);self.assertEqual(g.players[0]['hp'],8);self.assertEqual(g.players[1]['hp'],9)

    def test_seal_cannot_negate_divine(self):
        g=game();spell=put(g,0,'H3');divine=put(g,1,'H2');seal=put(g,0,'HK','back',ready=True)
        g.transact(0,dict(type='play',card=spell));g.transact(1,dict(type='play',card=divine))
        with self.assertRaises(RuleError):g.transact(0,dict(type='play',card=seal))

    def test_fusion_split_and_revival_traits(self):
        g=game();s3=put(g,0,'S3');mats=[put(g,0,'S6','front'),put(g,0,'S7')]
        g.transact(0,dict(type='play',card=s3,result='S9',materials=mats));settle(g)
        fusion=next(u for u in g.players[0]['front'] if g.base(u)=='S9');self.assertTrue(g.loyal(fusion));self.assertEqual(g.players[0]['hp'],11)
        c3=put(g,0,'C3');g.transact(0,dict(type='play',card=c3,mode='split',target=fusion));settle(g)
        self.assertEqual([g.base(u) for u in g.players[0]['front']],['S6','S7']);self.assertTrue(all(g.cards[u]['virtual'] for u in g.players[0]['front']));self.assertTrue(set(mats)<=set(g.players[0]['grave']));self.assertIn(fusion,g.players[0]['grave'])
        h4=put(g,0,'H4');g.transact(0,dict(type='play',card=h4,target=fusion));settle(g)
        self.assertTrue(g.loyal(fusion));self.assertEqual(g.players[0]['hp'],11)

    def test_fusion_ten_arrival(self):
        g=game();spell=put(g,0,'S3');mats=[put(g,0,'H6','front'),put(g,0,'H7'),put(g,0,'H8')];victim=put(g,1,'S8','front')
        g.transact(0,dict(type='play',card=spell,result='H10',materials=mats,arrival='front'));settle(g)
        f=g.players[0]['front'][0];self.assertEqual(g.attack(f),15);self.assertIn(victim,g.players[1]['grave'])

    def test_ritual_and_expansion(self):
        g=game();spell=put(g,0,'D2');mats=[put(g,0,b,'front') for b in ('D6','D7','D8')];victim=put(g,1,'S8','front')
        g.transact(0,dict(type='play',card=spell,mode='ritual',materials=mats));settle(g)
        r=g.players[0]['front'][0];self.assertTrue(g.cards[r]['ritual']);self.assertEqual(g.attack(r),15);self.assertIn(victim,g.players[1]['grave'])
        g=game();spell=put(g,0,'D2');g.transact(0,dict(type='play',card=spell,mode='deck',result='D6'));settle(g)
        uid=g.players[0]['front'][0]
        with self.assertRaises(RuleError):g.transact(0,dict(type='attack',card=uid))

    def test_equipment_sweep_and_multiattack(self):
        g=game();m=put(g,0,'S8','front');victims=[put(g,1,b,'front') for b in ('H6','H7')]
        eq=put(g,0,'H5');g.transact(0,dict(type='play',card=eq,target=m,mode='spear'));settle(g);self.assertEqual(g.attack(m),13)
        spell=put(g,0,'C5');cost=put(g,0,'S6');g.transact(0,dict(type='play',card=spell,target=m,cost=[cost]));settle(g)
        extra=put(g,0,'S5');g.transact(0,dict(type='play',card=extra));settle(g)
        g.transact(0,dict(type='attack',card=m));settle(g);self.assertEqual(g.players[1]['front'],[])
        g.transact(0,dict(type='attack',card=m));settle(g);self.assertEqual(g.players[1]['hp'],9)

    def test_steal_return(self):
        g=game();u=put(g,0,'S4');target=put(g,1,'S8','front')
        g.transact(0,dict(type='play',card=u,target=target));settle(g)
        self.assertIn(target,g.players[0]['front']);self.assertEqual(len(g.players[1]['hand']),2)
        g.transact(0,dict(type='end'));settle(g);self.assertIn(target,g.players[1]['front'])

    def test_exchange_and_mirror(self):
        g=game();u=put(g,0,'SQ');own=put(g,0,'S6');other=put(g,1,'H2');g.transact(0,dict(type='play',card=u));settle(g)
        self.assertIn(other,g.players[0]['hand']);self.assertIn(own,g.players[1]['hand']);self.assertFalse(g.revealed)
        g=game();g.last[1]=[dict(base='H3',success=True),dict(base='H2',success=False)]
        u=put(g,0,'SA');g.transact(0,dict(type='play',card=u));settle(g)
        self.assertEqual({g.base(v) for v in g.players[0]['hand']},{'H3','H2'})

    def test_domain_blast_and_release(self):
        g=game();u=put(g,0,'HQ','back',ready=True);target=put(g,1,'S8','front')
        g.transact(0,dict(type='play',card=u,blast=target));settle(g)
        self.assertTrue(g.source_live(u));self.assertIn(target,g.players[1]['grave']);self.assertEqual(g.players[0]['hp'],9)
        self.assertEqual(len(g.players[1]['hand']),4)
        g.transact(0,dict(type='release_domain',card=u));settle(g);self.assertIn(u,g.players[0]['grave'])

    def test_coffin_and_drop(self):
        g=game();own=put(g,1,'H6','front');coffin=put(g,1,'DQ','back',ready=True);new=put(g,0,'S8')
        g.transact(0,dict(type='summon',card=new));g.timer(g.stack[-1]['deadline']+.001)
        g.transact(1,dict(type='play',card=coffin,target=own,result='C9'));settle(g)
        self.assertIn(new,g.players[0]['grave']);self.assertEqual(g.base(g.players[1]['front'][0]),'C9')
        g=game();drop=put(g,1,'DJ','back',ready=True);cost=[put(g,1,'S6'),put(g,1,'S7')];u=put(g,0,'H3')
        g.transact(0,dict(type='play',card=u));g.timer(g.stack[-1]['deadline']+.001);g.timer(g.stack[-1]['deadline']+.001)
        g.transact(1,dict(type='play',card=drop,cost=cost));settle(g);self.assertEqual(g.players[0]['hand'],[])

    def test_definition_and_virtual_split(self):
        g=game();u=put(g,0,'CQ');m=put(g,0,'C10','front')
        g.transact(0,dict(type='play',card=u,target=m,suit='S',payment='hand'));settle(g)
        black3=put(g,0,'S3');g.transact(0,dict(type='play',card=black3,mode='split',target=m));settle(g)
        self.assertEqual(sorted(g.rank(v) for v in g.players[0]['front']),[6,7,8]);self.assertTrue(all(g.cards[v]['virtual'] for v in g.players[0]['front']))

    def test_definition_hand_restriction(self):
        g=game();u=put(g,0,'CQ');m=put(g,0,'C9');g.transact(0,dict(type='play',card=u,target=m,suit='S',payment='hand'))
        g.timer(g.stack[-1]['deadline']+.001)
        self.assertEqual(g.stack[-1]['kind'],'defined_cleanup')
        with self.assertRaises(RuleError):g.transact(0,dict(type='summon',card=m))
        settle(g);self.assertIn(m,g.players[0]['grave'])

    def test_skip_and_barrier(self):
        g=game();bar=put(g,0,'SJ');g.transact(0,dict(type='play',card=bar));settle(g)
        self.assertTrue(g.shielded(0));u=put(g,0,'SK');g.transact(0,dict(type='play',card=u));settle(g)
        self.assertEqual(g.turn,0);self.assertEqual(g.players[0]['hp'],8);self.assertEqual(g.cards[bar]['enemy_turns'],1)

    def test_emergency_search(self):
        g=game();g.players[0]['turns']=0
        top=next(u for u in g.players[0]['deck'] if g.base(u)=='H3');g.players[0]['deck'].remove(top);g.players[0]['deck'].append(top)
        g.begin_turn(0);self.assertIsNone(g.prompt)
        settle(g,lambda g,q:[q['options'][0]['value']])
        self.assertTrue(any(g.base(u)=='C8' for u in g.players[0]['hand']))

    def test_end_interruption_requires_new_declaration(self):
        g=game();six=put(g,1,'C6');g.transact(0,dict(type='end'))
        g.transact(1,dict(type='play',card=six));settle(g)
        self.assertEqual(g.turn,0);self.assertTrue(g.blocked(0))

    def test_revived_fusion_generates_new_virtual_materials(self):
        g=game();u=put(g,0,'S3');m=[put(g,0,'S6','front'),put(g,0,'S7')]
        g.transact(0,dict(type='play',card=u,result='S9',materials=m));settle(g)
        f=g.players[0]['front'][0];g.move(f,0,'grave')
        wake=put(g,0,'H4');g.transact(0,dict(type='play',card=wake,target=f));settle(g)
        split=put(g,0,'C3');g.transact(0,dict(type='play',card=split,mode='split',target=f));settle(g)
        self.assertTrue(set(m)<=set(g.players[0]['grave']));self.assertEqual([g.base(u) for u in g.players[0]['front']],['S6','S7']);self.assertTrue(all(g.cards[u]['virtual'] for u in g.players[0]['front']))

    def test_coffin_domain_preserves_both_fronts(self):
        g=game();domain=put(g,0,'HQ','back',ready=True,active=True)
        own=put(g,1,'H6','front');coffin=put(g,1,'DQ','back',ready=True);new=put(g,0,'S8')
        g.transact(0,dict(type='summon',card=new));g.timer(g.stack[-1]['deadline']+.001)
        g.transact(1,dict(type='play',card=coffin,target=own,result='C9'));settle(g)
        self.assertIn(new,g.players[0]['front']);self.assertIn(own,g.players[1]['front']);self.assertEqual(g.players[1]['hp'],9)

    def test_domain_ritual_block_has_no_cost_draw(self):
        g=game();put(g,1,'HQ','back',ready=True,active=True);u=put(g,0,'D2');m=[put(g,0,b,'front') for b in ('D6','D7','D8')]
        g.transact(0,dict(type='play',card=u,mode='ritual',materials=m));self.assertIsNone(g.prompt);settle(g)
        self.assertEqual(set(g.players[0]['front']),set(m));self.assertEqual(g.players[1]['hand'],[])

    def test_double_definition_agreement(self):
        g=game();q1=put(g,1,'CQ');m1=put(g,1,'C10','front');q0=put(g,0,'CQ');m0=put(g,0,'C9','front')
        g.transact(1,dict(type='play',card=q1,target=m1,suit='H',payment='hp'))
        g.transact(0,dict(type='play',card=q0,target=m0,suit='H',payment='hp'))
        self.assertEqual(g.prompt['context']['kind'],'double_definition')
        settle(g,lambda g,q:['agree'] if q['context']['kind']=='double_definition' else None)
        self.assertEqual(g.prop(m0)[0],'H');self.assertEqual(g.prop(m1)[0],'H')

    def test_divine_new_summon_and_post_steal(self):
        g=game();u=put(g,0,'S8');divine=put(g,1,'H2')
        g.transact(0,dict(type='summon',card=u));g.timer(g.stack[-1]['deadline']+.001)
        g.transact(1,dict(type='play',card=divine));settle(g);self.assertIn(u,g.players[0]['grave'])
        g=game();spell=put(g,0,'S4');target=put(g,1,'S8','front')
        g.transact(0,dict(type='play',card=spell,target=target));settle(g)
        divine=put(g,1,'H2');g.transact(1,dict(type='play',card=divine,target=spell));settle(g)
        self.assertIn(target,g.players[1]['front'])

    def test_domain_blast_negation_also_negates_domain(self):
        g=game();domain=put(g,0,'HQ','back',ready=True);victim=put(g,1,'S8','front');divine=put(g,1,'H2')
        g.transact(0,dict(type='play',card=domain,blast=victim))
        while g.stack[-1]['kind']!='domain_blast':g.timer(g.stack[-1]['deadline']+.001)
        g.transact(1,dict(type='play',card=divine));settle(g,lambda g,q:['whole_domain'] if q['context']['kind']=='domain_negate_all' else None)
        self.assertEqual(g.domains(1),[]);self.assertIn(victim,g.players[1]['front'])

    def test_response_affordability(self):
        g=game();u=put(g,0,'H3');divine=put(g,1,'H2');seal=put(g,1,'HK','back',ready=True)
        g.players[1]['hp']=1;g.transact(0,dict(type='play',card=u))
        self.assertNotIn(divine,g.available(1));self.assertNotIn(seal,g.available(1))
        g.players[1]['hp']=2
        self.assertNotIn(divine,g.available(1));self.assertIn(seal,g.available(1))

    def test_mirror_reads_immediately_previous_enemy_turn(self):
        g=game();g.transact(0,dict(type='end'));settle(g)
        spell=put(g,1,'H3');g.transact(1,dict(type='play',card=spell));settle(g)
        g.transact(1,dict(type='end'));settle(g)
        mirror=put(g,0,'SA');g.transact(0,dict(type='play',card=mirror));settle(g)
        self.assertTrue(any(g.base(u)=='H3' and g.cards[u].get('copy') for u in g.players[0]['hand']))

    def test_mirror_copies_enemy_time_skip(self):
        g=game();u=put(g,0,'SK');g.transact(0,dict(type='play',card=u));settle(g)
        g.transact(0,dict(type='end'));settle(g)
        mirror=put(g,1,'SA');g.transact(1,dict(type='play',card=mirror));settle(g)
        self.assertTrue(any(g.base(v)=='SK' for v in g.players[1]['hand']))

    def test_negated_tribute_cost_and_normal_use_are_not_refunded(self):
        g=game();monster=put(g,0,'C9');extra=put(g,0,'S7');tribute=put(g,0,'S6','front');divine=put(g,1,'H2')
        g.transact(0,dict(type='summon',card=monster,materials=[tribute]))
        self.assertIn(tribute,g.players[0]['grave']);self.assertTrue(g.players[0]['normal']);self.assertNotIn(monster,g.players[0]['hand'])
        g.transact(1,dict(type='play',card=divine));settle(g)
        self.assertIn(monster,g.players[0]['grave']);self.assertIn(tribute,g.players[0]['grave']);self.assertTrue(g.players[0]['normal'])
        with self.assertRaises(RuleError):g.transact(0,dict(type='summon',card=extra))

    def test_domain_inserted_into_tribute_summon_restores_exception(self):
        g=game();monster=put(g,0,'C9');extra=put(g,0,'S7');tribute=put(g,0,'S6','front');domain=put(g,1,'HQ','back',ready=True)
        g.transact(0,dict(type='summon',card=monster,materials=[tribute]))
        g.transact(1,dict(type='play',card=domain));settle(g)
        self.assertIn(monster,g.players[0]['hand']);self.assertIn(tribute,g.players[0]['front']);self.assertFalse(g.players[0]['normal'])

    def test_drop_tracks_cards_obtained_by_spending_new_cards(self):
        g=game();spell=put(g,0,'H3');old=put(g,0,'S7');s2=put(g,0,'S2','deck');six=put(g,0,'S6','deck')
        for u in (six,s2):g.players[0]['deck'].remove(u);g.players[0]['deck'].append(u)
        drop=put(g,1,'DJ','back',ready=True);cost=[put(g,1,'S6'),put(g,1,'S7')]
        g.transact(0,dict(type='play',card=spell));g.timer(g.stack[-1]['deadline']+.001);g.timer(g.stack[-1]['deadline']+.001)
        original_event=g.stack[-1]['id']
        g.transact(0,dict(type='play',card=s2,target=spell,cost=[six,old]));g.timer(g.stack[-1]['deadline']+.001)
        self.assertIn(spell,g.players[0]['hand'])
        g.transact(1,dict(type='play',card=drop,cost=cost,event=original_event));settle(g)
        self.assertIn(spell,g.players[0]['grave']);self.assertEqual(g.players[0]['hand'],[])

    def test_double_definition_objection_and_retarget(self):
        g=game();q1=put(g,1,'CQ');m1=put(g,1,'C10','front');q0=put(g,0,'CQ');m0=put(g,0,'C9','front')
        g.transact(1,dict(type='play',card=q1,target=m1,suit='H',payment='hp'))
        g.transact(0,dict(type='play',card=q0,target=m0,suit='H',payment='hp'))
        q=g.prompt;g.transact(0,dict(type='choose',prompt=q['id'],values=['oppose']))
        self.assertEqual(g.prompt['context']['kind'],'definition_retarget')
        q=g.prompt;g.transact(1,dict(type='choose',prompt=q['id'],values=[m1]));settle(g)
        self.assertEqual(g.prop(m1)[0],'H');self.assertEqual(g.prop(m0)[0],'H')

    def test_defined_domain_suspends_and_resumes_on_turn_end(self):
        g=game();domain=put(g,0,'HQ','back',ready=True,active=True);definition=put(g,0,'CQ')
        g.transact(0,dict(type='play',card=definition,target=domain,category='monster',payment='hp'));settle(g)
        self.assertIn(domain,g.players[0]['front']);self.assertEqual(g.domains(1),[])
        g.transact(0,dict(type='end'));settle(g)
        self.assertIn(domain,g.players[0]['back']);self.assertEqual(g.domains(1),[domain])

    def test_shield_expires_after_enemy_turn(self):
        g=game();m=put(g,0,'S6','front');shield=put(g,0,'D5');g.transact(0,dict(type='play',card=shield,target=m,mode='shield'));settle(g)
        self.assertEqual(g.attack(m),6)
        g.transact(0,dict(type='end'));settle(g);self.assertEqual(g.attack(m),11)
        g.transact(1,dict(type='end'));settle(g);self.assertEqual(g.attack(m),6);self.assertIn(shield,g.players[0]['grave'])

    def test_ritual_once_only_save_cost(self):
        g=game();body=put(g,0,'D10','front',ritual=True,materials=[],abilities=['S','H'],saved=False);cost=put(g,0,'S6')
        g.destroy(body)
        settle(g,lambda g,q:[cost] if q['context']['kind']=='ritual_save' else None)
        self.assertIn(body,g.players[0]['front']);self.assertTrue(g.cards[body]['saved']);self.assertEqual(g.cards[body]['abilities'],['H'])
        g.destroy(body);self.assertIn(body,g.players[0]['exile'])

if __name__=='__main__':unittest.main()
