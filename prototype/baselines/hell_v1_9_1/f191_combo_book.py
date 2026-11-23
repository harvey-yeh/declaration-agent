"""Public-view resource planning and reusable, named combination templates."""
from collections import Counter
import json

MONSTERS=[s+str(r) for s in 'SHCD' for r in range(6,11)]
BLACK3=['S3','C3'];BLACK2=['S2','C2'];EQUIP=['H5','D5'];COUNTER=['H2','HK','DK']

def pattern(key,title,groups,steps,bonus=5,condition=None):
    return dict(id=key,title=title,groups=groups,steps=steps,bonus=bonus,condition=condition)

PATTERNS=[
 pattern('define_backrow_split','伏牌定義再解除',[['CQ'],['SA','S2','S4','S5','SQ','SK','HA','H3','H4','H5'],BLACK3],['先蓋要轉換的牌與黑三','空手定義僅改怪獸屬性','解除合體還原戰靈','使用還原後的攻擊權'],7),
 pattern('burst','保留連擊，集中直攻',[['S5'],MONSTERS,MONSTERS],['建立兩具攻擊手','先用基本攻擊權','連擊補攻擊權','集中斬殺'],7),
 pattern('spear_sweep','裝矛跨門檻再震盪',[EQUIP,['C5'],MONSTERS],['裝矛至足以擊破全場','震盪','攻擊清場','其他怪直攻'],7),
 pattern('spear_break','一張矛跨越守軍',[EQUIP,MONSTERS],['保留裝備','需要跨過攻擊力門檻才裝矛','清守軍'],3),
 pattern('fusion_s','黑桃合體取得忠誠',[BLACK3,['S6','S7','S8'],['S6','S7','S8']],['召一素材','黑三合體','忠誠保護後續攻擊'],6),
 pattern('fusion_h','紅心合體強攻',[BLACK3,['H6','H7','H8'],['H6','H7','H8']],['召一素材','紅心合體加攻','擊破守軍'],6),
 pattern('fusion_s10','黑桃十清場',[BLACK3,['S6','S7','S8','S9'],['S6','S7','S8','S9'],['S6','S7','S8','S9']],['素材點數互異','合體十','選擇清前場或關鍵後場'],8),
 pattern('fusion_h10','紅心十清場',[BLACK3,['H6','H7','H8','H9'],['H6','H7','H8','H9'],['H6','H7','H8','H9']],['素材點數互異','合體十','清場後續攻擊'],8),
 pattern('split_reset','黑三還原攻擊權',[BLACK3],['先用合體戰靈攻擊','黑三解除','新虛擬素材重新進攻'],7,'used_fusion'),
 pattern('god_reset','自宣還原攻擊權',[['H2']],['先攻擊','保留二血以上生存預算','自宣合體戰靈','新虛擬素材進攻'],7,'used_fusion'),
 pattern('define_split','定義後解合體',[['CQ'],BLACK3],['先用九十攻擊','只改花色成合體族','黑三解除','新虛擬素材進攻'],8,'big_front'),
 pattern('define_diamond','定義方塊十取得雙能力',[['CQ']],['只改十的花色為方塊','忠誠及加攻','必要時內建震盪'],5,'ten_front'),
 pattern('revive_fusion','復活合體戰靈作新攻擊手',[['H4']],['從輪迴復活合體戰靈','使用種族能力','重新取得攻擊權'],5,'grave_fusion'),
 pattern('recover_fusion','黑二回收黑三',[BLACK2],['保留兩張可付代價牌','回收黑三','合體或解除續攻'],5,'grave_black3'),
 pattern('recover_counter','回收神宣保護連段',[BLACK2],['保留兩張代價','回收神宣','保留足以生存的血量','回答反制'],5,'grave_god'),
 pattern('heal_answer','先回血再保留反制',[['HA','DA'],COUNTER],['回血','取得反制血量預算','保護致勝連段'],5),
 pattern('used_fodder','用畢資源換血',[['DA']],['用完怪獸與矛的攻擊價值','獻祭用畢牌回血','重開宣封或時女預算'],4,'spent_assets'),
 pattern('stash_refill','先蓋關鍵牌再補滿',[['CA'],BLACK2+EQUIP+COUNTER],['蓋牌保存必要資源','補至四張','新牌支付代價'],4),
 pattern('special_exchange','升階巧取再奪反制',[['CQ'],['SQ']],['只改巧取屬性為特級','清空其他手牌','先手取得敵反制'],5),
 pattern('time_burst','時女延長已成形連段',[['SK'],['S5'],MONSTERS],['先使用基本攻擊權','連擊','時女跳回己方新回合','恢復攻擊繼續'],8),
 pattern('ritual','方塊儀式清場',[['D2'],['D6','D7','D8','D9'],['D6','D7','D8','D9'],['D6','D7','D8','D9']],['累積三具方塊素材','儀式','清場與新攻擊手'],8),
 pattern('ritual_deploy','方塊展開保留通常召喚',[['D2'],['D6','D7','D8'],MONSTERS],['方塊特召展開','保留通常召喚','形成多具攻擊手'],5),
 pattern('coffin','棺以低換高再續場',[['DQ'],MONSTERS],['提前蓋棺','新怪登場時犧牲低價怪','召九十穩定防線'],4),
 pattern('domain_conversion','域用畢轉為十',[['HQ'],['CQ']],['利用域阻擋九十','只改域屬性為怪獸','解除持續負擔並補前場'],4),
 pattern('mirror_resources','鏡像複製有效引擎',[['SA'],BLACK2+['H3','D3']],['觀察成功卷軸紀錄','鏡像','搭配抽牌與回收延長連段'],4),
]

RESOURCE={'H2':3.8,'HK':2.7,'DK':2.7,'S2':3.2,'C2':3.2,'S3':3.5,'C3':3.5,'CQ':3.8,'H4':3.0,'D4':2.1,'S5':3.1,'SK':3.5,'C6':3.6,'HJ':3.3,'DJ':2.5,'DQ':2.4,'HQ':2.5,'H5':1.9,'D5':1.9,'C5':2.4,'H3':2.2,'D3':2.0,'CA':2.0,'HA':2.2,'DA':2.8,'SA':2.8,'SQ':2.5}

def condition_met(p,name):
    front=p['front'];grave=p.get('grave') or []
    if not name:return True
    if name=='used_fusion':return any((c.get('fusion') or c.get('ritual')) and c.get('used',0) for c in front)
    if name=='big_front':return any(c['rank'] in ('9','10') for c in front)
    if name=='ten_front':return any(c['rank']=='10' for c in front)
    if name=='grave_fusion':return any(c['base'] in ('S9','S10','H9','H10') for c in grave)
    if name=='grave_black3':return any(c['base'] in BLACK3 for c in grave)
    if name=='grave_god':return any(c['base']=='H2' for c in grave)
    if name=='spent_assets':return any(c.get('used',0)>=c.get('attacks',1) for c in front) or any(c.get('mode')=='spear' and c.get('attacked') for c in p['back'])
    return False

def coverage(pattern,p):
    counts=Counter(c['base'] for z in ('hand','front','back') for c in p.get(z) or [] if c.get('base'))
    found=0
    for alternatives in sorted(pattern['groups'],key=len):
        code=next((b for b in alternatives if counts[b]>0),None)
        if code:counts[code]-=1;found+=1
    return found

def reserve_value(v,player):
    p=v['players'][player];hand=p.get('hand')
    def price(c):return RESOURCE.get(c['base'],1.4)*(.35 if c['base'] in ('H2','S5','SK') and p['hp']<=2 else .4 if c['base'] in ('HK','DK','S4','C4','HQ') and p['hp']<=1 else 1)
    value=p['hand_count']*1.8 if hand is None else sum(price(c) for c in hand)
    value+=sum(RESOURCE.get(c['base'],1.4)*.85+(.8 if c.get('ready') and c.get('category') in ('trap','counter') else 0) for c in p['back'] if c.get('base') and not c.get('active'))
    potential=0
    for pattern in PATTERNS:
        if not condition_met(p,pattern['condition']):continue
        count=coverage(pattern,p);total=len(pattern['groups'])
        if count==total:potential+=pattern['bonus']
        elif total>=3 and count==total-1:potential+=pattern['bonus']*.25
    value+=min(18,potential)*.55
    value+=sum(2.5 if c.get('fusion') and c['suit']=='S' else 1.5 if c.get('ritual') else 0 for c in p['front'])
    return value

def commitment(p,card):
    return min(8,sum(pattern['bonus']*.35 for pattern in PATTERNS if condition_met(p,pattern['condition']) and any(card['base'] in group for group in pattern['groups']) and coverage(pattern,p)>=max(1,len(pattern['groups'])-1)))

def action_adjustment(v,a):
    i=v['you'];p=v['players'][i];q=v['players'][1-i]
    cards={c['id']:c for person in (p,q) for z in ('hand','front','back','grave') for c in person.get(z) or [] if c.get('base')}
    card=cards.get(a.get('card'),{});base=card.get('base');target=cards.get(a.get('target'),{});ready=[c for c in p['front'] if not c.get('passive') and c.get('used',0)<c.get('attacks',1)]
    if a['type']!='play':return 0
    if base in EQUIP and a.get('mode','spear')=='spear':
        threshold=max((c['attack'] for c in q['front']),default=0)
        if not target or target.get('used',0)>=target.get('attacks',1) or not(target.get('attack',0)<=threshold<target.get('attack',0)+5):return -3 if any(c['base']=='DA' for c in p['hand']) and p['hp']<=3 else -14
    if base=='S5' and len(ready)<2:return -14
    if base=='SK' and not any(c.get('used') for c in p['front']) and not p['normal']:return -22
    if base in ('S4','C4') and q['hp']>3:return -10
    if base in ('HA','DA') and p['hp']>=6:return -8
    if (base=='C5' or a.get('mode')=='builtin') and len(q['front'])<2:return -16
    return 0

def purposeful_stash(p,card):
    if card['category'] in ('trap','counter') or len(p['hand'])>=6:return True
    if any(c['base'] in ('CA','CQ','CK','SQ') for c in p['hand']+p['back']):return True
    return any(c['category']=='monster' and c['rank'] in ('9','10') for c in p['hand']) and len(p['hand'])<=5

def action_token(v,a):
    own=v['players'][v['you']];known={c['id']:c for p in v['players'] for z in ('hand','front','back','grave') for c in p.get(z) or [] if c.get('base')}
    card=known.get(a.get('card'),{});target=known.get(a.get('target'),{})
    token={k:a[k] for k in ('type','mode','result','arrival','suit','category') if k in a}
    if card:token['base']=card['base']
    if target:token['target_base']=target['base'];token['target_own']=any(c['id']==target['id'] for z in ('hand','front','back','grave') for c in own.get(z) or [])
    if a.get('cost'):token['cost_count']=len(a['cost'])
    return token

def view_key(v):
    # Deliberately omits enemy hand/grave identities and all deck order/RNG.
    fields=('id','base','suit','rank','category','attack','used','attacks','active','ready','mode','passive','no_attack','hidden','equip')
    people=[]
    for p in v['players']:
        item={k:p[k] for k in ('hp','normal','deck','hand_count','grave_count')}
        for zone in ('hand','front','back','grave'):item[zone]=None if p.get(zone) is None else [{k:c[k] for k in fields if k in c} for c in p[zone]]
        people.append(item)
    return json.dumps([v['turn'],v['round'],people,v['effects'],v['log'][-8:]],sort_keys=True,ensure_ascii=False)
