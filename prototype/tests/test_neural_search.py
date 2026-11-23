import importlib.util
import random
import unittest
if importlib.util.find_spec('torch') is None:raise unittest.SkipTest('Optional neural tests need .rl-venv')
from cards import natural
from rl_duel.environment import DuelEnv
from rl_duel.search import determinize,visible_ids,clone


class Determinization(unittest.TestCase):
    def test_worlds_keep_what_the_actor_knows_and_resample_the_rest(self):
        env=DuelEnv(seed=41,hp=10,seat=0);game=env.game;actor=0
        view=game.snapshot(actor);known=visible_ids(view)|set(env.memories[actor].seen)
        before={u:c['base'] for u,c in game.cards.items()}
        changed=False
        for seed in range(5):
            world=clone(env);determinize(world.game,actor,world.memories[actor],random.Random(seed))
            after={u:c['base'] for u,c in world.game.cards.items()}
            for u in known:self.assertEqual(after[u],before[u])  # nothing the actor can see moves
            for owner,player in enumerate(game.players):
                pool=sorted(before[u] for zone in ('hand','grave','back','deck') for u in player[zone] if u not in known)
                self.assertEqual(sorted(after[u] for zone in ('hand','grave','back','deck') for u in world.game.players[owner][zone] if u not in known),pool)
                for u in world.game.players[owner]['back']:
                    if u not in known:self.assertNotEqual(natural(after[u]),'monster')
            changed|=any(after[u]!=before[u] for u in game.players[1]['hand'])
            self.assertEqual(before,{u:c['base'] for u,c in game.cards.items()})  # the real game is untouched
        self.assertTrue(changed)  # the opponent's hidden hand really is resampled


if __name__=='__main__':unittest.main()
