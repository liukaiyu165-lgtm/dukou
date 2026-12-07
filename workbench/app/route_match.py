"""Evidence contract for first-page direction recommendations."""
import json
from urllib.parse import urlsplit

PREFIX = '【渡口·起点匹配】\n'
FIELDS = ('direction','start','path','outcome','pitfall','fit','gap','trial','quote')
GUIDE = """这是起点匹配页。先从用户原话提取技能、已有资源、时间、限制（含否定）。有一个可检索的起点就先调用 dukou_search，别要求先选方向、产品或国家；完全没有线索才可追问。第一次用中性起点＋亲历查不同路径，不能预设用户英语差或已创业。首次只有教程、广告或弱匹配，换一个更短的同义起点再查。仅采纳描述亲身行动或明确转述个案的片段；标清是谁做的。缺信息写“原帖未交代”。优先一张卡，最多两张。每卡通过 dukou_reply 的 answer 字符串发送合法 JSON {"cards":[{"direction":"可试的方向","ref":1,"quote":"从该 ref 的 excerpt 逐字复制 6 到 60 个字符","start":"当事人的起点","path":"后来实际采取的行动","outcome":"原帖交代的结果","pitfall":"亲历者实际遇到的问题","fit":"用户哪句原话与案例哪个条件相似，为什么支持这个方向","gap":"差异、未知或不适用之处","trial":"用户在现有时间预算内能做的一次小测试"}]}。refs 数组只列卡片用到的编号。空结果或只有教程用 {"gap":"已查过的起点和证据缺口","question":"用一个问题补充线索"} 配 refs=[]。工具故障用 {"unavailable":"搜索暂未完成，说明原因"}。信息完全不足用 {"question":"一个具体的问题"}。禁止把相关建议、收入预测、推销内容写成当事人经历；不能编造结果或踩坑。"""

def text_field(data,key):
    value=data.get(key)
    return isinstance(value,str) and bool(value.strip())

def validate(answer,refs,items,searched):
    try:
        data=json.loads(answer)
    except ValueError:
        raise ValueError('起点匹配需要 JSON；按领取时的格式重新提交。') from None
    if not isinstance(data,dict):
        raise ValueError('起点匹配需要 JSON 对象。')
    if 'cards' not in data:
        valid = (set(data)=={'question'} and not searched and text_field(data,'question')
                 or set(data)=={'gap','question'} and searched and all(text_field(data,k) for k in data)
                 or set(data)=={'unavailable'} and text_field(data,'unavailable'))
        if not valid or refs:
            raise ValueError('材料不足时请返回相应的追问、缺口或搜索故障，不要给无来源方向。')
        return
    cards=data['cards']
    if not searched or not isinstance(cards,list) or not 1<=len(cards)<=2:
        raise ValueError('推荐前必须先用 dukou_search 检索起点；有可靠匹配才返回 1–2 张卡。')
    used=set()
    for card in cards:
        if not isinstance(card,dict) or not all(text_field(card,k) for k in FIELDS):
            raise ValueError('方向卡缺少字段；结果或踩坑不明确时填写“原帖未交代”。')
        ref=card.get('ref')
        if type(ref) is not int or not 1<=ref<=len(items):
            raise ValueError('请填写本轮知乎搜索结果中的编号。')
        item=items[ref-1]
        url=urlsplit(item.get('Url',''))
        host=url.hostname or ''
        quote=card['quote'].strip()
        if url.scheme!='https' or not (host=='zhihu.com' or host.endswith('.zhihu.com')):
            raise ValueError('该结果缺少可用的知乎原帖。')
        if not 6<=len(quote)<=60 or quote not in item.get('excerpt',''):
            raise ValueError('quote 必须逐字摘取对应 ref 的 excerpt（6–60字符），不能改写或省略。')
        used.add(ref)
    if used!=set(refs):
        raise ValueError('refs 必须与每张方向卡实际引用的编号一致。')
