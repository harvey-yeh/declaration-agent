"""Read-only policy snapshots and isolated, headless strength experiments."""
import copy
import hashlib
import importlib
import json
import re
import sqlite3
import sys
from pathlib import Path

SOURCE=Path(__file__).resolve().parent
MODULES=('ai_player','hell_ai','combo_book','combo_plans','combo_references','combo_evidence')


def freeze_policy(destination,prefix,modules=MODULES):
    destination=Path(destination);destination.mkdir(parents=True,exist_ok=True)
    hashes={}
    for name in modules:
        path=SOURCE/(name+'.py')
        if not path.exists():continue
        original=path.read_bytes();text=original.decode('utf-8-sig')
        for dependency in modules:
            text=re.sub(r'\bfrom '+re.escape(dependency)+r' import\b','from '+prefix+dependency+' import',text)
            text=re.sub(r'\bimport '+re.escape(dependency)+r'\b','import '+prefix+dependency,text)
        (destination/(prefix+name+'.py')).write_text(text,encoding='utf-8')
        hashes[name+'.py']=hashlib.sha256(original).hexdigest()
    manifest=dict(prefix=prefix,source_hashes=hashes,
                  frozen_hashes={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in destination.glob(prefix+'*.py')})
    (destination/'policy-manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    return manifest


def verify_policy(folder):
    folder=Path(folder);manifest=json.loads((folder/'policy-manifest.json').read_text(encoding='utf-8'))
    for name,expected in manifest['frozen_hashes'].items():
        if hashlib.sha256((folder/name).read_bytes()).hexdigest()!=expected:raise ValueError('Frozen baseline changed: '+name)
    return manifest


def load_policy(folder):
    folder=Path(folder);manifest=verify_policy(folder)
    if str(folder) not in sys.path:sys.path.insert(0,str(folder))
    return importlib.import_module(manifest['prefix']+'ai_player').Opponent


def read_knowledge(database):
    uri=Path(database).resolve().as_uri()+'?mode=ro'
    with sqlite3.connect(uri,uri=True) as connection:
        connection.row_factory=sqlite3.Row
        cards={row['code']:dict(row) for row in connection.execute('SELECT * FROM card_knowledge')}
        tactics={row['id']:dict(row) for row in connection.execute('SELECT * FROM tactics')}
        profiles={row['id']:json.loads(row['settings']) for row in connection.execute('SELECT * FROM difficulty_profiles')}
        lines=[dict(steps=json.loads(row['steps']),requirements=json.loads(row['requirements']),uses=row['uses'],wins=row['wins'])
               for row in connection.execute('SELECT * FROM combo_lines WHERE wins>0 ORDER BY wins DESC,uses DESC LIMIT 128')]
    return dict(cards=cards,tactics=tactics,profiles=profiles,lines=lines)


class LabStore:
    """Same immutable knowledge for both sides; no learning or live DB writes."""
    def __init__(self,knowledge):self.data=knowledge;self.decisions=0
    def knowledge(self):return tuple(copy.deepcopy(self.data[key]) for key in ('cards','tactics','profiles'))
    def combo_priors(self):return copy.deepcopy(self.data['lines'])
    def decision(self,*args,**kwargs):self.decisions+=1
    def record_combo(self,*args,**kwargs):pass


def wilson(wins,total,z=1.959963984540054):
    if not total:return [0,1]
    p=wins/total;denominator=1+z*z/total
    center=(p+z*z/(2*total))/denominator
    radius=z*((p*(1-p)/total+z*z/(4*total*total))**.5)/denominator
    return [max(0,center-radius),min(1,center+radius)]
