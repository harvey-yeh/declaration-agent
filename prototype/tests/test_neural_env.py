import copy
import importlib.util
import itertools
import unittest
if importlib.util.find_spec('numpy') is None:raise unittest.SkipTest('Optional RL environment needs requirements-rl.txt')
import numpy as np
from test_engine import game,put,settle
from rl_duel.actions import groups,prompt_options
from rl_duel.environment import DuelEnv
from rl_duel.features import STATE_DIM,ACTION_DIM,PublicMemory,encode_state,action_vector


class NeuralEnvironment(unittest.TestCase):
    def select(self,env,predicate):
        obs=env.observation();index=next(i for i,o in enumerate(obs.options) if predicate(o))
        return env.step(index,obs)

    def test_features_have_fixed_finite_shape(self):
        obs=DuelEnv(99).observation()
        self.assertEqual(obs.state.shape,(STATE_DIM,));self.assertEqual(obs.actions.shape[1],ACTION_DIM)
        self.assertTrue(np.isfinite(obs.state).all());self.assertTrue(np.isfinite(obs.actions).all())

    def test_hidden_opponent_cards_and_deck_order_do_not_change_observation_or_mask(self):
        g=game();g.turn=1;put(g,1,'CQ');put(g,1,'S2');put(g,1,'H2');put(g,1,'S8','front')
        secret=put(g,0,'H3');grave=put(g,0,'H4','grave');hidden=put(g,0,'HJ','back',ready=True)
        other=copy.deepcopy(g);other.cards[secret]['base']='H2';other.cards[grave]['base']='CK';other.cards[hidden]['base']='DQ'
        for p in other.players:p['deck'].reverse()
        a=DuelEnv(game=g).observation();b=DuelEnv(game=other).observation()
        np.testing.assert_array_equal(a.state,b.state);np.testing.assert_array_equal(a.actions,b.actions)
        for index,option in enumerate(a.options):
            if option['type']=='play' and option['card'] in (next(u for u in g.players[1]['hand'] if g.base(u)=='CQ'),next(u for u in g.players[1]['hand'] if g.base(u)=='S2')):
                ea=DuelEnv(game=copy.deepcopy(g));eb=DuelEnv(game=copy.deepcopy(other))
                oa=ea.step(index,ea.observation());ob=eb.step(index,eb.observation())
                np.testing.assert_array_equal(oa.state,ob.state);np.testing.assert_array_equal(oa.actions,ob.actions)

    def test_legal_self_negation_is_not_pruned_by_old_ai_preferences(self):
        g=game();g.turn=1;body=put(g,1,'S6','front');god=put(g,1,'H2')
        choices=[group for group in groups(g,1) if group['type']=='play' and group['card']==god]
        self.assertTrue(any(a.get('target')==body for group in choices for a in group['_plans']))

    def test_all_ten_two_card_payments_are_reachable(self):
        g=game();g.turn=1;source=put(g,1,'S2');target=put(g,1,'H3','grave')
        payments=[put(g,1,code) for code in ('C5','D5','H7','C7','S7')];env=DuelEnv(game=g)
        obs=self.select(env,lambda o:o['type']=='play' and o.get('card')==source)
        if obs.context['phase']=='plan':self.select(env,lambda o:o.get('target')==target)
        found=[]
        def walk(current):
            obs=current.observation()
            for index in range(len(obs.options)):
                trial=copy.deepcopy(current);trial.step(index,trial.observation())
                if trial.pending and trial.pending['phase']=='cost':walk(trial)
                else:
                    self.assertFalse(trial.error)
                    action=next(e['action'] for e in reversed(trial.trace) if e['type']=='action' and e['action'].get('card')==source)
                    found.append(frozenset(action['cost']))
        walk(env)
        self.assertEqual(set(found),{frozenset(pair) for pair in itertools.combinations(payments,2)})

    def test_optional_prompt_can_decline_or_select_any_allowed_subset(self):
        prompt=dict(minimum=0,maximum=2,options=[dict(value=str(i),label=str(i)) for i in range(4)])
        found=set()
        def walk(selected):
            for option in prompt_options(prompt,selected):
                if option['type']=='confirm_prompt':found.add(tuple(selected))
                else:walk(selected+[option['_index']])
        walk([])
        self.assertEqual(found,{items for n in range(3) for items in itertools.combinations(range(4),n)})

    def test_prompt_semantics_and_numeric_choices_are_encoded(self):
        g=game();view=g.snapshot(1);memory=PublicMemory();memory.update(view)
        view['prompt']=dict(text='儀式代價：自行選擇抽牌張數',minimum=1,maximum=1)
        first=encode_state(view,memory,dict(phase='prompt'))
        view['prompt']['text']='復棺：選擇一隻己方怪獸作祭品'
        self.assertFalse(np.array_equal(first,encode_state(view,memory,dict(phase='prompt'))))
        self.assertFalse(np.array_equal(action_vector(view,dict(type='pick_prompt',value='0')),action_vector(view,dict(type='pick_prompt',value='5'))))

    def test_normal_scroll_is_absent_during_summon_timing(self):
        g=game();g.turn=1;body=put(g,1,'S8');draw=put(g,1,'H3')
        g.transact(1,dict(type='summon',card=body))
        self.assertFalse(any(group['type']=='play' and group['card']==draw for group in groups(g,1)))

    def test_own_fusion_materials_are_remembered_from_owned_action(self):
        g=game();g.turn=1;first=put(g,1,'S6','front');second=put(g,1,'S8');fusion=put(g,1,'C3');env=DuelEnv(game=g)
        env.execute(1,dict(type='play',card=fusion,mode='fusion',result='S9',materials=[first,second]))
        env.observation();body=next(u for u in g.players[1]['front'] if g.base(u)=='S9')
        self.assertEqual(env.memories[1].fusion_materials[body],['S6','S8'])
        self.assertNotIn(body,env.memories[0].fusion_materials)

    def test_both_players_receive_counter_counter_opportunities(self):
        g=game();g.turn=0;attacker=put(g,0,'S8','front');reflect=put(g,1,'HJ','back',ready=True);seal=put(g,0,'HK','back',ready=True)
        g.transact(0,dict(type='attack',card=attacker));env=DuelEnv(game=g)
        self.assertEqual(env.observation().actor,1)
        self.select(env,lambda o:o['type']=='play' and o.get('card')==reflect)
        obs=env.observation();self.assertEqual(obs.actor,0)
        self.assertTrue(any(o['type']=='play' and o.get('card')==seal for o in obs.options))

    def test_paused_recovery_is_available_before_original_attack_resolves(self):
        g=game();g.turn=0;attacker=put(g,0,'S8','front');guard=put(g,1,'S6','front')
        recovery=put(g,1,'S2');target=put(g,1,'C3','grave');put(g,1,'D5');put(g,1,'C5')
        g.transact(0,dict(type='attack',card=attacker,target=guard));env=DuelEnv(game=g)
        self.select(env,lambda o:o['type']=='start_operation')
        obs=self.select(env,lambda o:o['type']=='play' and o.get('card')==recovery)
        if obs.context['phase']=='plan':obs=self.select(env,lambda o:o.get('target')==target)
        while env.pending and env.pending['phase']=='cost':obs=env.step(0,env.observation())
        self.assertIn(target,g.players[1]['hand']);self.assertTrue(g.operation)
        self.assertTrue(any(frame['kind']=='attack' for frame in g.stack))

    def test_step_limit_is_unfinished_and_never_an_hp_based_win(self):
        env=DuelEnv(85,max_decisions=1);obs=env.observation();env.step(0,obs)
        result=env.result();self.assertTrue(result['unfinished']);self.assertFalse(result['learner_win'])

    def test_definition_can_blind_name_any_card_without_peeking_at_hand(self):
        from rl_duel.features import CODES
        g=game();g.turn=1;define=put(g,1,'CQ');hidden=put(g,0,'C6');env=DuelEnv(game=g)
        obs=self.select(env,lambda o:o['type']=='play' and o.get('card')==define)
        obs=self.select(env,lambda o:o.get('target_zone')=='hand' and o.get('category')=='spell' and o.get('payment')=='hand')
        self.assertEqual({o.get('name') for o in obs.options if o.get('name')},set(CODES))
        self.assertTrue(any(o.get('blind') for o in obs.options))
        before=env.game.players[0]['hand'][:]
        self.select(env,lambda o:o.get('name')=='C6')
        self.assertFalse(env.error);self.assertEqual(env.game.players[0]['hand'],before)
        self.assertEqual(env.game.cat(hidden),'spell')

    def test_recovery_has_both_owner_selection_and_named_guess_branches(self):
        g=game();g.turn=1;source=put(g,1,'H4');put(g,0,'C9','grave');env=DuelEnv(game=g)
        obs=self.select(env,lambda o:o['type']=='play' and o.get('card')==source)
        blind=[o for o in obs.options if o.get('target_zone')=='grave' and o.get('target_player')==0]
        self.assertTrue(any(o.get('_guess_codes') for o in blind));self.assertTrue(any(not o.get('_guess_codes') for o in blind))

    def test_blind_name_features_are_identical_for_different_actual_hidden_cards(self):
        g=game();g.turn=1;define=put(g,1,'CQ');hidden=put(g,0,'C6');other=copy.deepcopy(g);other.cards[hidden]['base']='HK'
        observations=[]
        for match in (g,other):
            env=DuelEnv(game=match);self.select(env,lambda o:o['type']=='play' and o.get('card')==define)
            observations.append(self.select(env,lambda o:o.get('target_zone')=='hand' and o.get('category')=='spell' and o.get('payment')=='hand'))
        np.testing.assert_array_equal(observations[0].state,observations[1].state)
        np.testing.assert_array_equal(observations[0].actions,observations[1].actions)


if __name__=='__main__':unittest.main()
