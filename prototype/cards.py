"""Closed 52-card ruleset. Effective properties are computed, never overwrite identity."""
import re
SUITS={'S':'♠','H':'♥','C':'♣','D':'♦'}
NAMES={
'SA':'鏡像祕術','HA':'大地回春','CA':'天降祥瑞','DA':'神恩獻祭',
'S2':'祕術復甦','C2':'祕術復甦','H2':'神之宣諭','D2':'儀式降臨',
'S3':'靈魄合體','C3':'靈魄合體','H3':'慾望之泉','D3':'餽贈取捨',
'S4':'惑心之術','C4':'惑心之術','H4':'靈魂喚醒','D4':'靈識轉生',
'S5':'連擊之勢','C5':'震盪之力','H5':'攻守兼備','D5':'攻守兼備',
'C6':'偃息旗鼓','C8':'天降奇兵','SJ':'光輝屏障','CJ':'光輝屏障',
'HJ':'聖光反噬','DJ':'截落天機','SQ':'巧取豪奪','CQ':'形之重組','HQ':'禁錮之域','DQ':'棺典復降',
'SK':'回合掠奪','CK':'抹棄重生','HK':'奇策封鎖','DK':'奇策封鎖'}
TEXT={
'SA':'複製對手上回合成功的卷軸，但不可複製黑桃A；失敗或被無效的卷軸不計，唯紅心二失敗仍可複製。黑桃K成功後，從該張黑桃K起重新計算卷軸紀錄，之前的卷軸不計。本回合使用，每回合最多成功一次；被無效可重試，成功後不得藉黑二回收重用。絕不可於敵回合發動。',
'HA':'捨一手牌，對手抽一；指定玩家回一血。','CA':'己手少於三、敵手少於四，雙方補至四張。',
'DA':'破壞己方場上偶數張牌；每兩張回一血。破四以上令對手抽回血數張。',
'S2':'先捨二手牌並將本卡送入輪迴，再從任一輪迴取一卷軸；可選本卡或剛捨棄的卷軸。敵方輪迴須盲指名或交由對方選。暫停操作時，付代價並完成選擇後立即回收到手，原動作仍暫停。','C2':'先捨二手牌並將本卡送入輪迴，再從任一輪迴取一卷軸；可選本卡或剛捨棄的卷軸。敵方輪迴須盲指名或交由對方選。暫停操作時，付代價並完成選擇後立即回收到手，原動作仍暫停。',
'H2':'棄二血，可無效雙方場上任一張覆蓋或打開牌：普通怪獸、覆蓋牌進入輪迴；合體／儀式解除並還原素材。亦可無效待結算效果、召喚、單次抽牌或解除已成立禁攻；域被宣不發離場炸。不可被封。多個禁攻來源須分別解除。',
'D2':'儀式：三方塊戰靈召方塊十，對手自選抽0–5；展開：典籍方塊6–8或手牌方塊族特召，該次登場當回合禁攻。',
'S3':'合體：同族兩素材召九，三種不同點數召十；至少一素材在己場。同種合體怪可重複召喚。一般合體解除按原投入素材產生全新虛擬副本；梅花Q定義中的合體解除改用目前花色的六六／六七八。',
'C3':'合體：同族兩素材召九，三種不同點數召十；至少一素材在己場。同種合體怪可重複召喚。一般合體解除按原投入素材產生全新虛擬副本；梅花Q定義中的合體解除改用目前花色的六六／六七八。',
'H3':'抽二。','D3':'先抽三，開插入窗口後，自全部手牌捨二；不足則盡捨。',
'H4':'從任一輪迴特召戰靈；敵方須盲指名或交由對方選。','D4':'從任一輪迴取戰靈入手；敵方須盲指名或交由對方選。',
'S4':'棄一血、敵抽二，奪取敵戰靈至本回合結束；敵黑桃合體免疫。','C4':'棄一血、敵抽二，奪取敵戰靈至本回合結束；敵黑桃合體免疫。',
'H5':'矛：加五攻擊，本回合結束自動進入輪迴，未攻擊也到期；攻擊後可提前棄。盾：我方回合不加攻，僅對方回合加五，敵回合結束進入輪迴。可疊加。','D5':'矛：加五攻擊，本回合結束自動進入輪迴，未攻擊也到期；攻擊後可提前棄。盾：我方回合不加攻，僅對方回合加五，敵回合結束進入輪迴。可疊加。',
'S5':'棄二血，本回合己方戰靈多一次攻擊（含後登場者）。','C5':'捨一手牌，己方一隻攻擊力高於敵方全場者，本回合一次攻擊全場。',
'C6':'敵回合由手牌捨此卡，令敵方本回合不能再攻擊。','C8':'己方前三個專屬回合，先抽完回合牌並處理新入手反應，再判定手牌與自己場上是否都沒有怪獸；符合時可展示全部手牌，從典籍取得此牌。',
'SJ':'敵方專屬兩回合不能攻擊你。可再發動刷新；成功時舊光輝屏障進輪迴，己方最多一張持續在場。','CJ':'敵方專屬兩回合不能攻擊你。可再發動刷新；成功時舊光輝屏障進輪迴，己方最多一張持續在場。',
'HJ':'蓋滿一回合；敵攻擊宣告時破壞敵前場全部戰靈，強制結束其攻擊。',
'DJ':'蓋滿一回合；對手抽牌結算、出現「新入手」窗口時，捨二手牌，打落該批新入手牌及其衍生牌。包含回合起手與累傷補抽的整批牌。',
'SQ':'首攻首回合禁用。雙方亮全部手牌，己先取一、敵再取一；不可取回剛被拿走的牌。',
'CQ':'棄二血或全手牌，單次只能改變花色或屬性其中一項；有效定義未消失前，雙方皆不可再定義。屬性包含牌種與卷軸速度。卷軸／機關變成戰靈視為白板十，無種族能力、不可解合。原戰靈改花色形成的合體，解除時依目前花色產生虛擬六六（九）或六七八（十）。場上敵戰靈僅可改花色；非反制。雙方同時宣告仍依雙定義協定處理；被無效而未成立可重試。',
'HQ':'蓋滿一回合後可於任何效果結算前插入；敵抽二，鎖敵九十，敵起手多抽一。阻止復活九十；洗腦九十時域方選阻止移轉或移轉後被動。出／離場先付敵抽二＋己棄一血，再炸一張合法場上牌；炸牌另開反應窗口，可被宣、封無效。出場炸被無效時，反制方可選連域整張無效並入輪迴；域被無效離場不再炸牌。不可直接炸正在發動的牌。',
'DQ':'蓋滿一回合；敵新戰靈出現且己有戰靈，選一隻己方怪獸及該批新登場的敵怪作祭品，棄一血，從典籍特召九或十。敵黑桃合體免疫。',
'SK':'棄二血，直接跳過對手回合，進入下一個己方回合並抽牌、重置攻擊與通常召喚。對手不抽牌，期間不檢手牌上限。鏡像紀錄從這張黑桃K起算，原回合較早使用的卷軸不帶入。',
'CK':'首攻首回合禁用。雙方手牌入輪迴，各抽原手牌張數。',
'HK':'蓋滿一回合；棄一血，反制非特級卷軸／機關，或已發動留場牌；宣絕不可封。',
'DK':'蓋滿一回合；棄一血，反制非特級卷軸／機關，或已發動留場牌；宣絕不可封。'}
TEXT['H2']+=' 支付後須保留一血；禁止對方下次累傷補抽須在己方回合結束前宣言，一般起手、累傷與代價抽牌分別判定。'
TEXT['C8']+=' 取得本卡時，對手抽一張。'
TEXT['SA']+=' 虛擬卷軸在取得它的回合內可隨時放棄，包含已發動留場的虛擬光封、攻守兼備；正在等待結算的不可放棄。'
TEXT['C8']+=' 展示時後場蓋牌一併公開。'
for _code in ('S2','C2'):TEXT[_code]+=' 亦可籠統指定（如「紅心」「上級卷軸」「紅心卷軸」），由輪迴持有者從符合的卷軸中選一張；沒有符合者則無效。'
for _code in ('H4','D4'):TEXT[_code]+=' 亦可籠統指定（如「八」「黑桃」「黑桃八」「攻擊力最高」），由輪迴持有者從符合的戰靈中選一張；沒有符合者則無效。'
for _shield in ('SJ','CJ'):TEXT[_shield]+=' 同方僅一張持續有效；刷新至少須隔一回合。'
TEXT['CQ']+=' 卷軸與機關在任何牌區均只能改屬性，不可改種族（花色）；不能把黑三改成紅心三。白板十於定義有效時不可攻擊。手牌定義採棄牌代價時，除被定義牌外全手牌須棄；該張僅能以快於普通卷軸的方式操作，未用或被無效仍須棄。'
TEXT['HQ']+=' 惑心九／十僅於惑心發動後域才介入時適用移轉選擇；對方的域已生效時，惑心九／十不能空開。回合起手抽牌前不開插入窗口。'
TEXT['HQ']=TEXT['HQ'].replace('出／離場先付','出場或主動離場先付').replace('域被無效離場不再炸牌。','域被破壞、無效或當作代價離場均不能離場炸牌。主動離場須預先選擇是否炸牌與目標；出場抽二後先保留對手合法操作，再決定出場炸牌。')
TEXT['CK']+=' 雙方沒有剩餘手牌時不能空開。'
TEXT['H4']+=' 不能在己方輪迴無戰靈、且未選擇非空敵方輪迴時空開。'
RESERVE=['S10','H10','D10','S9','H9']
SPEED={'monster':1,'spell':2,'upper':5,'special':8,'trap':6,'counter':7}
SPEED_LABEL={'monster':'戰靈','spell':'普通卷軸','upper':'上級卷軸','special':'特級卷軸','trap':'普通機關','counter':'反制機關'}

def natural(code):
    rank=code[1:]
    if rank.isdigit() and 6<=int(rank)<=10:return 'monster'
    if code in ('S2','C2','H2'):return 'special'
    if code in ('S3','C3','CQ'):return 'upper'
    if code in ('HK','DK'):return 'counter'
    if code in ('HJ','DJ','HQ','DQ'):return 'trap'
    return 'spell'

SPEC_RANKS={'六':6,'七':7,'八':8,'九':9,'十':10,'6':6,'7':7,'8':8,'9':9,'10':10}
SPEC_SUITS={'黑桃':'S','紅心':'H','梅花':'C','方塊':'D','S':'S','H':'H','C':'C','D':'D'}
SPEC_CATEGORIES={'普通卷軸':('spell',),'上級卷軸':('upper',),'特級卷軸':('special',),'普通機關':('trap',),'反制機關':('counter',),
                 '卷軸':('spell','upper','special'),'機關':('trap','counter')}
SPEC_HIGHEST=('攻擊力最高','最高攻擊力','最強','攻擊最高')

def parse_spec(name):
    """A generic grave request (2026-11-15 ruling) such as 「八」「黑桃」「黑桃八」「攻擊力最高」「紅心卷軸」「上級卷軸」.

    Returns the request as a dict, or None when the text is not generic (a precise card code or name, or empty)."""
    text=str(name or '').strip()
    for suffix in ('族戰靈','戰靈','族'):
        if text.endswith(suffix) and len(text)>len(suffix):text=text[:-len(suffix)]
    if not text or text.upper() in NAMES or text in NAMES.values() or text in ('紅五','黑二','黑三','黑四','黑J','紅K','秘術復蘇'):return None
    if re.fullmatch(r'[SHCD](?:A|[2-9]|10|J|Q|K)',text.upper()):return None
    if text in SPEC_HIGHEST:return dict(highest=True)
    spec={}
    for key,category in sorted(SPEC_CATEGORIES.items(),key=lambda kv:-len(kv[0])):
        if text.endswith(key):spec['category']=category;text=text[:-len(key)];break
    for key,suit in sorted(SPEC_SUITS.items(),key=lambda kv:-len(kv[0])):
        if text.startswith(key) and (len(text)==len(key) or text[len(key):] in SPEC_RANKS):spec['suit']=suit;text=text[len(key):];break
    if text in SPEC_RANKS:spec['rank']=SPEC_RANKS[text];text=''
    if text or not spec:return None
    if spec.get('rank') and spec.get('category'):return None
    return spec


def named_nonmonster(name):
    """Classify a public declaration, never inspect the hidden target."""
    name=str(name or '').strip()
    if name in ('紅五','黑二','黑三','黑四','黑J','紅K','秘術復蘇'):return True
    codes=[code for code,label in NAMES.items() if name.upper()==code or name==label or name.startswith(code+' ')]
    return bool(codes) and all(natural(code)!='monster' for code in codes)


def properties(c):
    d=c.get('definition') or {}
    # Scrolls/traps never gain a different identity/tribe, including old saves
    # carrying an invalid suit-only definition from an earlier implementation.
    suit=(d.get('suit') if natural(c['base'])=='monster' else None) or c['base'][0]
    category=d.get('category') or natural(c['base'])
    orig=natural(c['base'])
    rank=int(c['base'][1:]) if orig=='monster' else 0
    if category=='monster' and orig!='monster':rank=10
    # A changed suit changes tribe; the printed effect remains the original card's.
    return suit,rank,category

def blank_ten(c):
    """A scroll/trap made into a monster has only a ten's printed power."""
    return natural(c['base'])!='monster' and properties(c)[2]=='monster'


def describe(c):
    suit,rank,category=properties(c)
    code=c['base'];d=c.get('definition')
    name=NAMES.get(code,'戰靈')
    reserve_text={
        'S9':'合體九：同族兩隻六至八，至少一隻在己場。合體召喚登場回復一血。絕對忠誠，免疫洗腦、復棺與敵方定義；捨一手牌可發動內建震盪，須攻擊力高於敵方全場。可被解除合體。',
        'H9':'合體九：同族兩隻六至八，至少一隻在己場。合體召喚登場回復一血，攻擊力額外加五。可被解除合體。',
        'S10':'合體十：同族三隻六至九且點數各異，至少一隻在己場。合體召喚登場回復一血，並選破壞敵前場全部、敵後場至多兩張、或敵全部手牌入輪迴。具黑桃絕對忠誠與內建震盪，可被解除合體。',
        'H10':'合體十：同族三隻六至九且點數各異，至少一隻在己場。合體召喚登場回復一血，並選破壞敵前場全部、敵後場至多兩張、或敵全部手牌入輪迴。攻擊力額外加五，可被解除合體。',
        'D10':'儀式體：方塊二以己場三隻方塊六至九召喚。儀式召喚登場回復一血並破壞敵方場上全部牌，兼具黑桃忠誠／內建震盪與紅心加五攻擊。首次遭效果破壞時，可捨一手牌並放棄一種能力以免於破壞。'}
    effect=TEXT.get(code,reserve_text.get(code,'攻擊力為點數。通常召喚每回合一次；九需一祭品、十需二祭品。'))
    if code in ('S9','S10','H9','H10'):effect+=' 備用區可重複合體召喚，每次產生獨立怪獸。一般合體解除保留原素材組合；若正在梅花Q定義中，則改用目前花色的六六／六七八，皆為全新虛擬素材。'
    if blank_ten(c):
        effect='定義視為白板十：攻擊力十，暫失原卷軸／機關效果，不取得合體、儀式或種族能力，不可解除合體；定義有效時不可攻擊。定義消失或進入輪迴時還原。'
    elif d and category=='monster' and rank in (9,10):
        if suit=='S':effect+=' 目前定義為黑桃族：忠誠免疫洗腦、復棺與敵方定義；捨一手牌可用內建震盪。'
        elif suit=='H':effect+=' 目前定義為紅心族：攻擊力額外加五。'
        elif suit=='D' and rank==10:effect+=' 目前定義為方塊十：兼具紅心加五、黑桃忠誠及內建震盪；不重發儀式召喚出場效果。'
    return dict(id=c['id'],base=code,suit=suit,rank=str(rank) if category=='monster' else code[1:],name=name,
                category=category,speed=SPEED[category],text=effect,
                defined=bool(d),virtual=c.get('virtual',False),owner=c['owner'],restricted=bool(c.get('restricted')))
