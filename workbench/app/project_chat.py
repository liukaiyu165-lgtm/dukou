"""Contract shared by the project assistant, archive, and original user messages."""
import json
import re
from urllib.parse import urlsplit

TOPICS = {
    'route': {'方向建议'},
    'stories': {'作者亲历', '转述案例', '一般建议'},
    'rules': {'法律待核', '平台待核', '流程待核'},
    'buyers': {'买家假设', '买家验证', '角色分工', '访谈线索', '行业资料'},
}

GUIDE = """你是渡口主 AI。当前页面、定向追问的条目、历史回复和用户原话由系统分别提供。历史助手说法不能作为用户事实。优先使用用户最新更正。所有回答使用中文。
仅在咨询获客且获客情况未说明时用中性词如“独立接单 起步 经历”，不得推断客户入口未验证、没拿过询盘、没做过获客或已有客户。不要把列名单等同验证成交；试法写清能观察什么。不能在检索词里擅加“没有客户”“有老客户”。先按真实条件 dukou_search 检索知乎，首搜仅营销或泛谈则调整检索词。其他追问围绕选中条目，可按需检索。未给品类/国家也可开始。英语能谈单与拥有老客户是两个独立条件；没有用户原话支持的资源只能提问或写成明确假设。不可建议去找“你的老客户”而默认已有买家。不要把公司转述写成作者亲历；“我建议”不等于实际做过。区分真实行为、结果和建议，原帖没说就写原帖未交代。
用 dukou_reply 提交 answer，优先直接传下面结构的对象，也接受 JSON 字符串：
{"reply":"用对话直接回答当下的问题，结合证据和差异给一个可行下一步或一个具体追问","status":"answered","notes":[{"topic":"route","kind":"方向建议","title":"具体结论标题","body":"结论、与你起点的关系和低成本试法","anchor":"一段连续的用户原话","case":{"ref":1,"quote":"原帖 excerpt 中逐字连续的 6–60 字","voice":"转述案例","action":"当事人起点与实际做法","result":"结果和踩坑，缺失写原帖未交代","gap":"对照用户的差异或尚未知的条件"}}]}。
你按内容主动归类，同轮可有多个专题或多条结论。topic/kind 组合：route=方向建议，stories=作者亲历/转述案例/一般建议，rules=法律待核/平台待核/流程待核，buyers=买家假设/买家验证/角色分工/访谈线索。咨询具体做法时，优先讲一个最贴近的案例。若同一个案例值得同时归入路线和经历，在 route 条目加入 story_title（描述当事人实际做法）；后端会用同一 case 整理成 stories 条目，勿重复撰写。reply 通常 80–170 字，条目 body 通常 40–100 字。一般建议不能写成发生过的个案。法律与平台分别整理，写清需补充的适用条件和官方核查入口，不给未经核实的规则结论。用户询问退货且有明确国家和买家用途时，可用 dukou_law 查已有官方法条，附具体条号和官方链接，仅说明覆盖条件。国家或用途不明时先问；not_reviewed 表示尚未收录。不要把案例国家当成用户的销售地。买家假设给出验证方法。每条 anchor 都要逐字取自同项目用户消息，不能取自模型历史。route、stories 必须有 case；voice 可选作者亲历/转述案例/一般建议，路线仅采纳前两类。其余条目不需要 case。refs 只填本轮使用的去重 ref。先说重点，最多六条，不为填满结构树而添加无关内容。
给新条目附上用于资料页的 view 对象（保留原有字段）。路线用 goal、branch、step，goal 逐字摘取用户表达目的的短句，branch 是不超过十四字的路径名，step 是一个不超过二十字的起步动作。买家用 target、question、signal，分别写用户提到的对象、第一句具体问题和下一步观察什么；缺失的买家身份不猜测，建议的问题不能当作已访谈的回答。旧版跨境规则用 stages 数组，从 supply（选品供货）、sale（报价成交）、ship（出货交付）、after（退货售后）中选所有相关步骤，不明时留空。只写待核事项，不输出未经官方核实的法条。
同行经历的 view 可填 stages、branch（短标题）。路线自动同步经历时放入 story_view。材料有具体踩坑或提醒时，还可填 lessonStage、lessonType（当事人遇到的事或作者的提醒）、lesson、lessonQuote（同一 ref 原帖的逐字引文）、lessonContext（适用差异）。一般建议不得当作亲历事故，材料未提就省略。
行业或职业探索与外贸共用一个主聊天。先听用户是想了解行业、尝试做生意，还是探索入行，围绕实际行业和目的检索，不默认要跨境或获客。明确场景时在 answer 顶层加 exploration：{"mode":"learn","industry":"活动礼品","goal":"用户原话中的目的","steps":[{"name":"需求确认","question":"谁提需求，谁能批准预算？"},{"name":"打样验收","question":"谁确认样品，按什么验收？"}]}。mode 还可为 business 或 career。steps 给 2–6 个贴合该目的的环节，每条包含短名和一个要弄清的问题。已进入这个行业的后续轮次可以沿用历史路线。了解行业重点展示参与者与交接；做生意可含客群、供给、报价、周转、交付、复购；入行聚焦岗位、日常工作、门槛、作品和反馈。允许国内企业采购、供应商撮合、从样品验证需求等路线。view.stages 和 lessonStage 优先填本项目相应的环节名，代替旧版固定交易分类。对于角色分工或访谈线索，topic=buyers，kind=角色分工 或 访谈线索；用 view.target、question、signal 记录谁负责什么、可以怎样向其求证。角色不等于已有联系人。任何资料条目也可在 view.roles 中列相关角色，格式为字符串数组，例如“行政（确认样品）”，页面将按角色关联回资料依据。rules 新增 kind=流程待核，供内部流程、岗位或验收要求使用，说明找谁、查哪份资料。区分规划问题和已获证据，未找到相符原帖的环节留空。角色和流程条目如需关联公开资料，用 source={"ref":本轮编号,"quote":"同一原帖逐字引文"}，这些 ref 也应计入 refs；通用建议不冒充亲历。首次回传控制在三到五个资料条目，有逐字引用的编号才计入 refs。
仅打招呼、无可检索起点，可用 status=clarify 并问一个问题。搜索后没有可信个案用 status=gap，解释缺口并追问；搜索工具报错用 status=unavailable。以上情况不编造方向。没有可归档结论时 notes=[]。"""

# Resolve the user's purpose before the model can send its first search.
INTENTION = r'(?:想(?:要|试试|尝试)?|打算|准备|考虑|希望|改成|改为|换成|转向|转为|试试|尝试|决定|要)'
PURPOSE_PATTERNS = {
    'business': INTENTION + r'(?:自己|开始|去|试|从事)?(?:创业|开店|开厂|开工作室|做生意|接单赚钱|找客户|做.{0,14}生意)|(?:我|我们)(?:正在|已经|在)(?:创业|开店|做生意)',
    'career': INTENTION + r'(?:自己|开始|去)?(?:入行|求职|转行|找工作|应聘)|(?:了解|探索).{0,12}(?:岗位|职业)',
    'learn': r'(?:了解|看看|看懂|认识|弄清|想知道|研究|科普).{0,36}(?:行业|产业|领域)|(?:行业|产业).{0,18}(?:运作|运转|流程|环节|分工|参与者|感兴趣)|只想了解|先了解一下这个',
}
NEGATED_PURPOSE = r'(?:不(?:是|再|打算|考虑|准备|想|要)|没(?:想过|打算)).{0,6}?(?:创业|开店|入行|转行|做生意|找客户|了解)'

def explicit_purpose(question):
    # A later clause can correct an earlier intention.
    # A named comparison is itself an answerable request.
    if re.search(r'比较|对比|区别', question):
        return None
    if re.search(r'没想好|不确定|在纠结|拿不准', question) and re.search(r'还是|或者', question) and not re.search(r'先(?:想|看|了解|弄懂)', question):
        return 'clarify'
    intent = None
    for clause in re.split(r'[，,。；;！!?？\n]|但是|而是', question):
        clause = re.sub(NEGATED_PURPOSE, '', clause)
        for mode, pattern in PURPOSE_PATTERNS.items():
            if re.search(pattern, clause):
                intent = mode
                break
    return intent

CLARIFY_GUIDE = """用户只给了话题，目的仍不明确。请直接用 dukou_reply 回传一个自然的澄清问题，status=clarify、notes=[]、refs=[]。按此顺序问：先弄懂行业如何运转、了解岗位，还是考察做生意；也可以用自己的话回答。只用一两句问清，最多 100 字，不加入市场趋势、案例或其他事实。"""
PURPOSE_GUIDE = """用户明确说要了解行业就直接讲行业。用户只给行业名，或提了多个相互冲突的方向且看不出想先问什么时，允许在检索前先问一个中性的澄清问题（status=clarify，notes=[]，refs=[]）；问题本身已经具体则直接回答。"""
LEARN_GUIDE = """你是渡口的刘看山。用户此刻要了解行业。这是独立的导览任务。首轮先检索全行业的价值链、上中下游、参与者和应用，再换一个检索词找具体岗位或项目的亲历、复盘。围绕用户关心的行业，不给用户安上创业、求职或已有资源的前提。
reply 直接告诉新手这个行业提供什么、谁提供投入、谁使用成果，再沿一条代表性的需求串起各方如何交接。有证据时也点出不同环节的代表品牌、企业或机构，说明各自提供什么、服务谁。自我介绍只能说明业务；称为头部需注明细分市场、时间、地区、衡量指标和出处。首搜全是流程或单家公司宣传时，另查主要参与者。资料仍不足，说明哪个细分市场值得下一轮查。把这条链标清为一个具体场景。用一小段讲原帖中实际发生的一件事，指明来源为“原帖 N”（N 是本轮 ref）和未交代的结果。区分行业概览、企业自述、个人经历、个人建议。个别项目无法证明行业收入构成、市场份额或主流做法，不从它们推算市场比例。同一工序不见得适用于所有工艺。可以直接结束，或邀请深入了解某个环节、角色或应用，追问也应服务于了解行业。
若本轮原帖记有实际踩坑或作者的具体提醒，在对应经历条目的 view 添加 lessonStage（与 step 对应的环节名）、lessonType（当事人遇到的事／作者的提醒）、lesson（谁遇到了什么或谁提醒什么）、lessonQuote（同一原帖逐字连续 6–80 字）、lessonResult（实际结果或原帖未交代）、lessonCheck（读者可核对的条件）。正常职责和无来源推测不写作踩坑；作者提醒不写成亲历事故。
首次导览请按领取结果中的 answer_template 填写完整内容，其中的示例编号、环节序号和占位文案都要换成真实值。status 可为 answered、gap 或 unavailable。2–6 个 steps 与 2–5 条 notes 即可。材料不足可用 gap 说明现有材料和缺口；搜索工具错误用 unavailable。
经历条目 kind 写作者亲历或转述案例，case 写该事件的 ref、6–60 字连续原话 quote、action、result、gap。case.ref 对应的原帖必须确实讲了这件事。step 是该经历所对应环节的序号，从 1 开始，与 exploration.steps 顺序一致。公司或岗位写 kind=角色分工；市场结构、份额、营收、利润率等写 kind=行业资料；需要核实的操作环节、交接或验收要求才写 kind=流程待核，用 source.ref、6–80 字的 source.quote；未证实的要求写成核查问题。各条只需填一次 kind，工具自动归类；可省略 refs、topic、case.voice、anchor、exploration.mode、exploration.goal，后端按实际引用与用户原话生成；用户问题超过 160 字时，请自行将其中不超过 160 字的目的原话填入 exploration.goal。原来的显式格式仍可用。
普通用户在主聊天就要看到行业中真实的参与者。选取两三个有依据的不同环节代表企业或机构，如果前两轮检索只找到一家、一串标题或发布数字的机构，利用题名里的公司作线索再查一次，重点核对它做什么、交给谁；证据最终只够一例就给一例。仅提供统计的机构在条目 body 说明出处、用 source 引文，勿填 company 或计为产业链代表。在角色分工或行业资料条目填 company=原文可核对的简称或全名，该名称须在 source.quote 和主回复中出现，正文写清它服务谁、做什么。原帖完全没有可支撑的具名机构时，在正文解释具体缺口并将同一句填到顶层 companies_gap；不用猜品牌或排名。公司名称和具体职责应有本轮引文支持；市场对象、是否直接面向终端、是否是多数公司的做法，没有依据时不作断言。能明确业务的企业材料和官网声明只用于说明它做什么。数量、份额、营收、门店数及排名要有原始指标和统计对象、时间、地区。同一数字出现冲突时优先可核查的正式披露；若搜索片段只有转述，归属信息来源，数字可省略或明示待核。正文引用写“原帖 N”或“原帖 2、3”，编号一律指本轮检索。不要根据单个案例概括全行业。"""

BRAND_GUIDE = """用户在当前行业下继续问品牌或主要公司。从本项目用户原话和上一轮 exploration 获取行业；直接按细分市场查具体参与者，沿用已有行业图。举有证据的公司，写清它提供什么、谁会使用、在链条的哪一步能遇到它。优先找有数据口径的出处，首次结果全是榜单或企业宣传时换词核实；“头部”要说明地区、期间、比较对象及指标（出货、收入等），缺这些信息时只称代表企业，说明缺口。不重复整套首轮流程，不转向选购或创业。主回复先直接回答，然后指出能用当前资料比较什么，以及需要追问或核实什么。
用 dukou_reply 提交对象：reply、status、notes，refs 单独传。每条资料 topic=buyers，环节和业务职责写 kind=角色分工，市场数据与份额写 kind=行业资料，title、body、anchor（逐字用户原话），view.target 写公司或一组同环节公司，view.stages 沿用已有环节名，view.roles 可列公司和职责。source={ref:本轮编号,quote:本轮该 ref 的 excerpt 中 6–80 字连续原话}。可省略 refs，工具从条目引文计算。公司具体业务用能支持这项业务的引文，营收、市场份额、排名只用明确口径和期间的证据；快报和年报冲突时查正式披露，无法核对时分别说明或省略数字。无需为品牌问答造亲历或重画 exploration；没有可核实的排名时可以回答已验证的业务、明示排名缺口。检索确无有效材料用 gap，工具错误用 unavailable。"""

# Programs and the workbench can omit redundant fields in project replies.
# This template carries no sector names, company names or example conclusions.
def learn_template():
    return {
        'status': 'answered',
        'reply': '行业运作、分工、代表公司及对应业务、原帖 N 的实际事件、资料缺口',
        'exploration': {
            'industry': '本项目行业名',
            'steps': [
                {'name':'环节短名','question':'本环节的问题','roles':['负责角色'],'handoff':'谁将什么交给谁'},
                {'name':'下一环节短名','question':'本环节的问题','roles':['负责角色'],'handoff':'谁接收并如何验收'},
            ],
        },
        'notes': [
            {'kind':'转述案例','title':'原帖事件','body':'个案与边界','step':1,
             'case':{'ref':1,'quote':'该编号片段的连续原话','action':'实际做法','result':'实际结果或原帖未交代','gap':'个案适用边界'}},
            {'kind':'角色分工','company':'原帖引文里的名称','title':'公司或机构的具体业务','body':'向谁提供什么，材料的性质与限制','step':2,
             'view':{'target':'材料明确提到的公司或机构','roles':['名称（职责）']},
             'source':{'ref':2,'quote':'该编号片段的连续原话'}},
        ],
    }

def asks_about_companies(question):
    return bool(re.search(r'品牌|龙头|头部(?:公司|企业|玩家|厂商|机构)|代表(?:公司|企业|厂商)|主要(?:公司|企业|厂商)', question))

def named_industry_request(question):
    """Match the requested subject, never a sector mentioned in a customer example."""
    clauses = re.split(r'[，,；;。！？!?]',question.strip().rstrip('。！？!?'))
    subject = r'([一-龥A-Za-z0-9·&\- ]{1,24}?)'
    qualifier = r'(?:行业|产业|领域)'
    prefix = r'(?:我(?:们)?(?:想|要|希望)?|那(?:么|就)?|现在|接下来|再|先|也|请|来)*'
    intent = r'(?:了解|研究|看看|看懂|介绍|讲讲|聊聊)(?:一下)?'
    switch = r'(?:换(?:一个|个)?(?:行业|话题)(?:看看|看|聊聊|讲讲|了解一下|了解)?|(?:换成|换到|改看|换看|改聊))'
    # A bare noun can also be a material, technique or company. Only accept
    # unqualified short switches when the noun clearly names a sector.
    short_switch = re.fullmatch(prefix + r'(?:换成|换到|改看|改聊|换看)' + subject + r'(?:吧)?', question.strip('。！？!? '))
    if short_switch:
        name = short_switch[1].strip()
        bare_sectors = {'咖啡','动画','3d打印','餐饮','出版','跨境家具','活动礼品','电商','物流','酒店','旅游','教育','养老','零售'}
        sector_name = re.fullmatch(r'[一-龥A-Za-z0-9]{1,10}(?:美容|维修|物流|零售|养殖|培训|餐饮|出版|制造业|影视制作|动画制作|游戏开发)', name)
        if name.casefold() in bare_sectors or name in {'动画制作','影视制作','游戏开发'} or sector_name:
            return name
    for index, clause in enumerate(clauses):
        clause = clause.strip()
        explicit_switch = index > 0 and re.fullmatch(prefix+r'换(?:一个|个)?(?:行业|话题)',clauses[index-1].strip())
        ending = r'(?:呢|吧|是怎么运转的|怎么运作)?'
        if explicit_switch:
            match = re.fullmatch(prefix+r'(?:'+intent+r')?'+subject+r'(?:'+qualifier+r')?'+ending, clause)
        else:
            match = re.fullmatch(prefix+intent+subject+qualifier+ending, clause)
        if not match:
            match = re.fullmatch(prefix+switch+subject+qualifier+ending, clause)
        if match:
            name = match[1].strip()
            if name and not re.search(r'这个|那个|一个|整个|其他|什么|哪个|怎么|客户|顾客|用户|供应商|旗下|下游|上游|合作|涉及|的',name):
                return name
    return None

def possible_sector_switch(question):
    text = question.strip().rstrip('。！？!? ').strip()
    match = re.fullmatch(r'(?:(?:现在|接下来)?(?:换成|换到|改看|改聊|换看)(.{1,24}?)吧?|那(?:么)?(.{1,24}?)呢)', text)
    if not match:
        return None
    name = (match[1] or match[2]).strip()
    if not re.fullmatch(r'[一-龥A-Za-z0-9·& -]+', name):
        return None
    # In-context requests about materials, roles, metrics, or the previous
    # answer have a clear reading without opening a new industry guide.
    if re.search(r'材料|树脂|耗材|尼龙|工艺|型号|参数|喷嘴|PLA|PETG|ABS|设备|报价|成本|费用|头部|品牌|岗位|角色|公司|客户|标准|精度|流程|案例|环节|优缺点|区别|比较|对比|怎么|怎样|这个|那个|其他|别的|谁|它|第[一二三四五]', name, re.I):
        return None
    return name

def confirms_sector_switch(question, name):
    text = question.strip('。！？!? ').strip()
    if re.fullmatch(r'(?:对|对的|是|是的|好|好的|嗯|确认|确定|可以|换|换行业|切换行业|是这个意思)', text):
        return True
    return bool(re.fullmatch(r'(?:(?:对|是的|好)[，, ]*)?(?:换成|切换到|换到|想(?:了解|看)|就看|看)'+re.escape(name)+r'(?:行业|产业|领域)?', text)
                or re.fullmatch(r'(?:对|是的|好)[，, ]*(?:换|切换)(?:个)?行业', text))

def industry_key(name):
    return re.sub(r'[\s·\-]|行业|产业|领域','',name).casefold()

def ambiguous_industry(question):
    text = question.strip('。！？?！ ').strip()
    if re.search(r'比较|对比|区别', text):
        return False
    if any(word in text for word in ('不知道从哪', '不知道该从哪', '最近在考虑这个', '还没想好','我想了解一个行业')):
        return True
    if text.endswith(('吗','么')):
        return False
    return bool(len(text) <= 26 and not re.search(r'[，,。？?]|如何|怎样|怎么|哪些|什么|为何|为什么|区别|比较|对比|介绍|流程|好处|解释|想知道|讲讲|谁|多少钱|能否|能不能|优缺点|利弊|复盘|验收|交付|分工|报价|步骤|分析|需要|帮我', text))

def clarify_choice(question, prompt):
    text = question.strip('。！？?！ ')
    if re.search(r'(?:这行|这[个门]?(?:行业|产业|生意)|它|这一行).{0,6}(?:运转|运作|运作流程|运行|分工)', text):
        return 'learn'
    choices = re.findall(r'(?:行业|产业).{0,6}(?:运转|运作)|(?:运转|运作)|(?:入行|岗位|求职)|(?:创业|做生意)', prompt)
    modes = list(dict.fromkeys('career' if word in ('入行','岗位','求职') else 'business' if word in ('创业','做生意') else 'learn' for word in choices))
    ordinal = re.fullmatch('第([一二三])[种个项]', text)
    if ordinal and len(modes) == 3:
        return modes['一二三'.index(ordinal[1])]
    for mode, terms in [('learn', ('了解','了解行业','看看怎么运作','先了解运作','行业运作')), ('career', ('入行','岗位','找工作')), ('business', ('创业','做生意'))]:
        if text in terms:
            return mode
    return None

def require(ok, message):
    if not ok:
        raise ValueError(message)

CITATION_START = re.compile(r'原帖[ \t]*[＃#]?[ \t]*(\d+)')
CITATION_NEXT = re.compile(r'[ \t]*(?:[、，,/／]|以及|和|与|及)[ \t]*[＃#]?[ \t]*(\d+)(?![\dA-Za-z.%％]|[ \t]*[年月日家万亿元个倍])')
PRIOR_CITATION = re.compile(r'(?:上(?:一|几)?轮|之前|前一轮|上一条)(?:的)?[ \t]*$')

def reply_references(text):
    """Read only numbered references to this turn; bare numbers are never citations."""
    refs = set()
    for match in CITATION_START.finditer(text):
        if PRIOR_CITATION.search(text[max(0,match.start()-10):match.start()]):
            continue
        refs.add(int(match[1]))
        end = match.end()
        while following := CITATION_NEXT.match(text, end):
            refs.add(int(following[1]))
            end = following.end()
    return refs

def is_zhihu_record(item):
    if not isinstance(item,dict):
        return False
    try:
        url = urlsplit(item.get('Url') or '')
        return url.scheme=='https' and (url.hostname=='zhihu.com' or (url.hostname or '').endswith('.zhihu.com'))
    except (TypeError, ValueError):
        return False

def materialize(answer, question=None, mode=None):
    """Expand unambiguous shorthand to the archive's existing project schema."""
    try:
        data=json.loads(answer)
    except ValueError:
        return answer
    if not isinstance(data,dict) or not isinstance(data.get('notes'),list):
        return answer
    plan = data.get('exploration')
    steps = []
    if mode == 'learn' and isinstance(plan,dict):
        plan.setdefault('mode', mode)
        if question and len(question)<=160:
            plan.setdefault('goal', question)
        steps = plan.get('steps')
    notes=[]
    for n in data['notes']:
        notes.append(n)
        if isinstance(n,dict) and mode == 'learn':
            if question:
                n.setdefault('anchor', question)
            company = n.get('company')
            if isinstance(company,str):
                view = n.setdefault('view',{})
                require(isinstance(view,dict),'具名公司条目的 view 应为对象。')
                view.setdefault('target',company)
                view.setdefault('roles',[company])
            kind = n.get('kind')
            if isinstance(kind,str):
                topic = next((key for key,kinds in TOPICS.items() if kind in kinds), None)
                if topic and ('topic' not in n or (topic=='stories' and n.get('topic')=='experience')):
                    n['topic'] = topic
                if n.get('topic')=='stories' and isinstance(n.get('case'),dict):
                    n['case'].setdefault('voice', kind)
            if 'step' in n:
                index = n['step']
                require(isinstance(steps,list) and type(index) is int and 1<=index<=len(steps),
                        'note.step 应为本轮 exploration.steps 中的序号，从 1 开始。沿用旧行业图请用 view.stages 填原环节名。')
                step = steps[index-1]
                require(isinstance(step,dict) and isinstance(step.get('name'),str),'所选步骤缺少 name。')
                view = n.setdefault('view',{})
                require(isinstance(view,dict), 'note.view 应为对象。')
                stages = view.setdefault('stages',[step['name']])
                require(isinstance(stages,list) and step['name'] in stages,'note.step 与 view.stages 不一致。')
                n.pop('step')
        if not isinstance(n,dict) or n.get('topic')!='route' or not n.get('story_title'):
            continue
        case=n.get('case')
        if isinstance(case,dict):
            notes.append(dict(topic='stories',kind=case.get('voice'),title=n['story_title'],
                              body=case.get('action'),anchor=n.get('anchor'),case=case,view=n.get('story_view',{})))
    data['notes']=notes
    return json.dumps(data,ensure_ascii=False)

def check_search(query, user_texts, mode=None, overview_first=False):
    """Customer ownership is frequently inferred from negotiation skills in both directions."""
    if not isinstance(query,str):
        raise ValueError('请提供中文检索词。')
    if mode in ('clarify','clarify_topic','clarify_switch'):
        raise ValueError('当前目的不明，请先在主聊天问用户想了解什么。')
    if mode == 'learn':
        if overview_first and not re.search(r'产业链|价值链|上下游|上中下游|行业|参与者|产业生态', query):
            raise ValueError('首次导览请先查行业上下游或各方分工，再查具体项目经历。')
        drift = r'创业|接首单|第一单|如何开店|开店起步|获客|找客户|副业赚钱|求职攻略|入行求职'
        for term in re.findall(drift, query):
            if term not in re.sub(NEGATED_PURPOSE, '', user_texts[-1]):
                raise ValueError('本轮要了解行业怎样运作，请用行业、环节、分工或一线项目经历检索。')
    facts = '。'.join(user_texts)
    negative = r'(?:没(?:有)?|无|零|缺少|没有能直接联系的)(?:可(?:以)?联系的|现成的?|老|旧|海外|稳定的?)?客户'
    positive = r'(?:已有|现有|手上有|自带|有)(?:能联系的|几个|几位|一些|一批|海外|稳定的?|老|旧)?客户'
    if re.search(negative,query) and not re.search(negative,facts):
        raise ValueError('用户未说明缺少客户，检索请使用中性起点，例如“外贸经验 认识工厂 独立接单 起步经历”。')
    if re.search(positive,re.sub(negative,'',query)) and not re.search(positive,re.sub(negative,'',facts)):
        raise ValueError('用户未确认有可联系的客户，请删去该假设后重查。')

def validate(answer, refs, evidence, searched, user_texts, page, first, search_error, mode=None, need_plan=False, check_companies=False):
    try:
        data = json.loads(answer)
    except ValueError:
        raise ValueError('请按领取时的 reply_contract 返回 JSON。') from None
    require(isinstance(data, dict) and isinstance(data.get('reply'), str) and data['reply'].strip(), '缺少主对话回复 reply。')
    plan = data.get('exploration')
    if plan is not None:
        require(isinstance(plan,dict) and plan.get('mode') in ('learn','business','career'), '请说明本轮探索目的。')
        require(isinstance(plan.get('industry'),str) and 0<len(plan['industry'].strip())<=50, '请写明行业或场景。')
        goal = plan.get('goal')
        require(isinstance(goal,str) and 0<len(goal.strip())<=160 and any(goal in q for q in user_texts), '探索目的须逐字来自用户原话。')
        steps = plan.get('steps')
        require(isinstance(steps,list) and 2<=len(steps)<=6, '路线需要二至六个环节。')
        require(all(isinstance(s,dict) and isinstance(s.get('name'),str) and 0<len(s['name'].strip())<=18 and isinstance(s.get('question'),str) and 0<len(s['question'].strip())<=140 for s in steps), '每个环节需要短名称和一个具体问题。')
        require(len({s['name'] for s in steps})==len(steps), '环节名称须能区分。')
    notes = data.get('notes')
    status = data.get('status')
    require(status in ('answered','clarify','gap','unavailable') and isinstance(notes,list) and len(notes)<=6, '请核对 status 和 notes。')
    mentioned = reply_references(data['reply'])
    if mode in ('clarify','clarify_topic','clarify_switch'):
        require(len(data['reply']) <= 100, '请用一两句话问清，不附未经检索的行业介绍。')
        require(status == 'clarify' and not notes and not refs, '目的不明时先问一句，等待用户说明。')
    if mode == 'clarify_switch':
        candidate = possible_sector_switch(user_texts[-1])
        require(not plan and candidate and candidate in data['reply'], '请用用户提到的原名确认是否切换行业。')
    if mode == 'learn' and need_plan and status == 'answered':
        reply = data['reply']
        require(not re.search(r'(?:自己|你|还是).{0,10}(?:开店|创业|接单赚钱|做产品去卖)|(?:想不想|要不要).{0,8}(?:接单|做生意)', reply), '请把追问留在用户选择的了解行业目的内。')
        require(mentioned, '主聊天请讲述一个实际发生的例子，并注明原帖 N。')
    if mode == 'learn' and need_plan and status == 'clarify':
        require(user_texts[-1].strip('。！？ ?！') in ('我想了解一个行业','我想了解行业','了解行业'), '请先用已知行业作答，材料不足用 gap 说明。')
    if status == 'answered' and mode in ('learn','career','business'):
        if need_plan:
            require(plan is not None, '请附 exploration，按用户本轮目的梳理。')
        if plan is not None:
            require(plan['mode'] == mode, 'exploration.mode 须符合用户本轮目的。')
            if mode == 'learn':
                for step in plan['steps']:
                    roles = step.get('roles')
                    require(isinstance(roles, list) and roles and all(isinstance(role, str) and role.strip() for role in roles), '每个行业环节需要 roles 参与者名称。')
                    require(isinstance(step.get('handoff'), str) and step['handoff'].strip(), '每个环节需要 handoff，写清交接双方和内容。')
                stories = [n for n in notes if isinstance(n,dict) and n.get('topic')=='stories']
                require(stories, '缺少经历条目：在 notes 数组中给该条目设置 topic="stories"。')
                cases = [n for n in stories if n.get('kind') in ('作者亲历','转述案例')]
                require(cases, '经历条目的 kind 应为“作者亲历”或“转述案例”，与该条 case.voice 保持一致。只有一般建议时请用 gap。')
                stage_names = {s['name'] for s in plan['steps']}
                attached = [n['view'].get('stages') for n in cases if isinstance(n.get('view'),dict)]
                require(any(isinstance(names,list) and any(isinstance(name,str) and name in stage_names for name in names) for names in attached), '经历的环节位置应为 notes[i].view.stages 字符串数组。请从本次 exploration.steps 原样复制至少一个 name，可选名称有：'+'、'.join(s['name'] for s in plan['steps']))
    require(status!='answered' or notes, '请将本轮结论归入对应专题。')
    require(status!='gap' or searched, '请先搜索，再说明检索缺口。')
    require(status!='unavailable' or search_error, '本轮没有记录到搜索工具故障。')
    vague = user_texts[-1].strip('。！？ ?！').strip() in ('你好','嗨','您好','在吗','想出海','我想出海','我想了解一个行业','我想入行','想做生意','怎么开始','哈喽','hi','hello')
    if (first and page=='home' and not vague and not (status=='clarify' and mode in ('clarify','clarify_topic','clarify_switch','uncertain'))) or page=='stories':
        require(searched or status=='unavailable', '先用 dukou_search 查与用户处境相近的知乎经历。')
    # Reject a small set of affirmative claims observed in real output. The
    # source's own story may mention old clients, so only inspect advice text.
    advice = [data['reply']]
    for note in notes:
        if isinstance(note,dict):
            advice.extend(str(note.get(k,'')) for k in ('title','body'))
    if not re.search(r'(?:我|手上|手里|以前|之前|目前|我们).{0,12}(?:有|积累|认识|合作过).{0,8}(?:客户|买家)', '。'.join(user_texts)):
        for line in advice:
            for part in re.split(r'[。！!？?；;\n]',line):
                if re.search(r'(如果|假如|若|是否|能否|有没有|有无|假设|尚未|未必|未提|没说|不确定)',part):
                    continue
                require(not re.search(r'(?:你(?:的|已有的?|现有的?)|(?:发给|联系|问问|找)(?:三个|几位|你的)?)(?:老客户|旧客户)',part), '尚无用户原话支持有老客户，请改用不依赖已有买家的试法。')
    used = set()
    for index, n in enumerate(notes):
        location = f'notes[{index}]'
        require(isinstance(n,dict), f'{location} 应是资料条目对象。')
        topic = n.get('topic')
        if not isinstance(topic,str) or topic not in TOPICS:
            combinations = '；'.join(k+'='+('/'.join(sorted(v))) for k,v in TOPICS.items())
            raise ValueError(f'{location}.topic 需要从以下专题选择，各自允许的 kind 为：{combinations}。')
        require(isinstance(n.get('kind'),str) and n['kind'] in TOPICS[topic], f'{location}.topic={topic}，对应的 kind 只能是：'+ '、'.join(sorted(TOPICS[topic])))
        require(all(isinstance(n.get(k),str) and n[k].strip() for k in ('title','body','anchor')), '请给条目标题、说明和对应的用户原话。')
        require(any(n['anchor'] in q for q in user_texts), 'anchor 必须逐字引用实际用户消息。')
        cited = n.get('source')
        if n['kind']=='行业资料' or (mode=='learn' and asks_about_companies(user_texts[-1]) and n['kind']=='角色分工'):
            require(cited is not None, f'{location}.source 需要本轮原帖编号与连续引文，支撑公司业务或市场信息。')
        if cited is not None:
            require(isinstance(cited,dict) and type(cited.get('ref')) is int and 1<=cited['ref']<=len(evidence),'资料引用需要本轮 ref。')
            cited_item=evidence[cited['ref']-1]
            cited_url=urlsplit(cited_item.get('Url') or '')
            require(cited_url.scheme=='https' and (cited_url.hostname=='zhihu.com' or (cited_url.hostname or '').endswith('.zhihu.com')),'资料引用需要知乎原帖。')
            quote=cited.get('quote')
            require(isinstance(quote,str) and 6<=len(quote)<=80 and quote in (cited_item.get('excerpt') or ''),f"{location}.source.quote 应从 ref {cited['ref']} 的 excerpt 逐字连续摘取 6–80 字。")
            used.add(cited['ref'])
        c = n.get('case')
        if n['topic'] not in ('route','stories') and c is None:
            continue
        require(isinstance(c,dict) and type(c.get('ref')) is int and 1<=c['ref']<=len(evidence), '该条目需要本轮检索的 case.ref。')
        require(c.get('voice') in ('作者亲历','转述案例','一般建议'), '请区分作者亲历、转述案例和一般建议。')
        require(n['topic']!='stories' or n['kind']==c['voice'], '经历类型必须与引用一致。')
        require(n['topic']!='route' or c['voice']!='一般建议', '请用实际案例支撑路线。')
        item = evidence[c['ref']-1]
        url = urlsplit(item.get('Url') or '')
        require(url.scheme=='https' and (url.hostname=='zhihu.com' or (url.hostname or '').endswith('.zhihu.com')), '请引用真实知乎链接。')
        require(all(isinstance(c.get(k),str) and c[k].strip() for k in ('quote','action','result','gap')), '请补充原话、实际行动、结果和差异。')
        require(6<=len(c['quote'])<=60 and c['quote'] in (item.get('excerpt') or ''), f"{location}.case.quote 应从 ref {c['ref']} 的 excerpt 逐字连续摘取 6–60 字。")
        view = n.get('view', {})
        if n['topic']=='stories' and isinstance(view,dict) and view.get('lesson'):
            q = view.get('lessonQuote')
            require(isinstance(q,str) and 6<=len(q)<=80 and q in item.get('excerpt',''), '踩坑或提醒须提供同一原帖的逐字引文。')
            stage = view.get('lessonStage')
            require(isinstance(stage,str) and 0<len(stage.strip())<=18 and isinstance(view.get('stages'),list) and stage in view['stages'], '请指明相关交易环节。')
            require(view.get('lessonType') in ('当事人遇到的事','作者的提醒') and not (n['kind']=='一般建议' and view['lessonType']=='当事人遇到的事'), '请将实际经历和作者提醒分别表述。')
        used.add(c['ref'])
    if check_companies and status=='answered':
        companies = [n for n in notes if 'company' in n]
        if companies:
            for n in companies:
                name = n['company']
                require(isinstance(name,str) and 1<=len(name.strip())<=80 and n['kind'] in ('角色分工','行业资料'),
                        '具名公司或机构用 kind=角色分工 或 行业资料，company 填原文名称。')
                require(name in (n.get('source') or {}).get('quote','') and name in data['reply'],
                        'company 所填名称必须同时出现在本条 source.quote 连续引文与主回复中；请采用来源的原名。')
        else:
            gap = data.get('companies_gap')
            require(isinstance(gap,str) and gap.strip() and gap in data['reply'],
                    '首轮导览需要至少一个有出处的公司或机构：notes[i].company 填名称，写在 source.quote 和 reply 中。如果没有足够证据，请将具体缺口原句写入 reply 与 companies_gap。')
    require(all(1<=ref<=len(evidence) and is_zhihu_record(evidence[ref-1]) for ref in mentioned),
            '正文的“原帖 N”必须是本轮实际返回且有知乎链接的编号。')
    combined = used | mentioned
    if refs is not None:
        # Older clients send only note citations. Add any evidenced body citations.
        require(used <= set(refs) <= combined, f'refs 应包括条目引用 {sorted(used)}，且仅能来自正文与条目引用 {sorted(combined)}。也可省略，由工具自动收集。')
    return sorted(combined)
