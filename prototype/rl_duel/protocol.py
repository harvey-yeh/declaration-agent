"""Explicit, checkpointed credit-assignment recipes; no silent objective changes."""
import math


LEGACY=dict(version=1,gae_clock='engine',gamma=.999,gae_lambda=.95)
DEFAULT=dict(version=2,gae_clock='decision',gamma=.999,gae_lambda=.99)


def resolve_protocol(previous=None,*,clock=None,gamma=None,lam=None,upgo=None,resuming=False,allow_change=False):
    old=dict(previous or LEGACY);base=old if resuming else DEFAULT
    result=dict(version=2 if (clock or base['gae_clock'])=='decision' else 1,
                gae_clock=clock or base['gae_clock'],gamma=base['gamma'] if gamma is None else gamma,
                gae_lambda=base['gae_lambda'] if lam is None else lam)
    # Recipes without UPGO keep their original key set, so older runs resume unchanged.
    if (base.get('upgo',False) if upgo is None else upgo):result['upgo']=True
    if result['gae_clock'] not in ('engine','decision'):raise ValueError('Unknown GAE clock')
    if not math.isfinite(result['gamma']) or not 0<result['gamma']<=1:raise ValueError('Gamma must be in (0,1]')
    if not math.isfinite(result['gae_lambda']) or not 0<=result['gae_lambda']<=1:raise ValueError('GAE lambda must be in [0,1]')
    if resuming and result!=old and not allow_change:
        raise ValueError('Credit-assignment protocol changed; review and use --allow-training-migration')
    return result


def discount_steps(row,clock='decision'):
    if clock=='engine':return max(0,row['elapsed'])
    if clock!='decision':raise ValueError('Unknown GAE clock')
    steps=row.get('decision_steps',int(row.get('elapsed',0)>0))
    if steps not in (0,1):raise ValueError('A decision transition must take zero or one step')
    return int(steps)
