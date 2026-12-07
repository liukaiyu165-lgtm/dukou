"""Reviewed excerpts from national legislation for a specific transaction question."""

REVIEW_DATE = '2026-12-07'
COUNTRIES = {'ES':'西班牙', 'DE':'德国'}
BUYERS = {'trade':'店铺进货', 'consumer':'个人网购'}
BOE = 'https://www.boe.es/buscar/act.php?id='
GERMAN = 'https://www.gesetze-im-internet.de/'
CISG = 'https://uncitral.un.org/en/texts/salegoods/conventions/sale_of_goods/cisg'
# Official consolidations are linked at article level; a review is dated, not perpetual.
BOOK = {
    'ES': {
        'trade': {
            'scope':'若交易构成西班牙法下的商事买卖，先分清数量、质量或隐藏瑕疵，以及买家何时收货、检验和通知。',
            'sale':'在报价和合同中写清验收方式、包装与质量标准，以及发生瑕疵时向谁通知。',
            'after':'买家为什么要求退货？包装货物的数量或质量问题与内部瑕疵分属不同条文。先对收货日、发现日和通知记录。',
            'sources':[
                ['西班牙《商法典》第 336 条','包装货物数量或质量争议及检验条件',BOE+'BOE-A-1885-6627#art336'],
                ['第 342 条','内部瑕疵的异议期限',BOE+'BOE-A-1885-6627#art342']]},
        'consumer': {
            'scope':'经营者与消费者订立远程商品买卖合同。买家为店铺转售而采购时，须另查商事买卖。',
            'sale':'若消费者享有撤回权，订约前须告知行使条件、期限和程序，并提供示范表格。',
            'after':'普通远程购物的撤回期通常为十四个自然日。核对收货和告知情况；依消费者规格制作或明显个性化的商品有例外。质量瑕疵属另一问题。',
            'saleSources':[['《消费者与用户保护法》汇编第 97.1(j) 条','订约前的告知义务',BOE+'BOE-A-2007-20555#a97']],
            'afterSources':[['第 102 条','一般撤回权',BOE+'BOE-A-2007-20555#a102'],['第 103(c) 条','定制商品例外',BOE+'BOE-A-2007-20555#a103'],['第 104 条','通常起算点',BOE+'BOE-A-2007-20555#a104'],['第 105 条','未告知撤回权',BOE+'BOE-A-2007-20555#a105']]}},
    'DE': {
        'trade': {
            'scope':'须先确认该买卖对双方都属于商行为，并且有关争议适用德国《商法典》。',
            'sale':'报价时可先约定到货后由谁检查、向谁报告瑕疵，并保留送达和通知记录。',
            'after':'按正常营业流程可行时，买家应在交付后及时检验；发现瑕疵应及时通知。通常检查无法发现的瑕疵，要单看发现后的通知。',
            'sources':[['德国《商法典》第 377 条','商事买卖的检验与瑕疵通知',GERMAN+'hgb/__377.html']]},
        'consumer': {
            'scope':'先确认是享有法定撤回权的消费者远程购物，并核对商品和合同是否属于例外。',
            'sale':'检查撤回权告知。法律规定的告知尚未完成，会影响撤回期何时开始。',
            'after':'享有撤回权时，通常期限为十四天。普通单次送货先看收货日，分批交付和遗漏告知另有起算规则。',
            'saleSources':[['德国《民法典》第 356(3) 条','告知与期限起算',GERMAN+'bgb/__356.html']],
            'afterSources':[['德国《民法典》第 355(2) 条','一般期限',GERMAN+'bgb/__355.html'],['第 356(2)、(3) 条','收货、分批交付和告知条件',GERMAN+'bgb/__356.html']]}}
}

def lookup(country, buyer, stage):
    entry = BOOK.get(country, {}).get(buyer)
    if not entry or stage not in ('sale','after'):
        return {'status':'not_reviewed'}
    sources = entry.get('sources') or entry[stage+'Sources']
    return dict(status='reviewed', reviewed=REVIEW_DATE, country=COUNTRIES[country],
                buyer=BUYERS[buyer], scope=entry['scope'], step=entry[stage], sources=sources,
                crossBorder=CISG if buyer=='trade' else None)

def catalog():
    return {country:{buyer:{stage:lookup(country,buyer,stage) for stage in ('sale','after')}
                     for buyer in BUYERS} for country in COUNTRIES}

def read_article(country, buyer, stage, article=1):
    """Fetch one indexed article. No project data or user text is sent."""
    from datetime import datetime, timezone
    from html.parser import HTMLParser
    from urllib.parse import urldefrag
    from urllib.request import Request, urlopen

    entry = lookup(country,buyer,stage)
    if entry['status']!='reviewed':
        return entry
    if type(article) is not int or not 1<=article<=len(entry['sources']):
        raise ValueError('请选择列表中的法条。')
    title,_,url = entry['sources'][article-1]
    page,fragment = urldefrag(url)

    class Paragraphs(HTMLParser):
        def __init__(self):
            super().__init__()
            self.depth = 0
            self.block = self.capture = 0
            self.paragraphs = []
            self.parts = []
        def handle_starttag(self,tag,attrs):
            attrs = dict(attrs)
            if tag=='div':
                self.depth += 1
                if fragment and attrs.get('id')==fragment:
                    self.block = self.depth
                if country=='DE' and 'jurAbsatz' in attrs.get('class','').split() and not self.capture:
                    self.capture = self.depth
            if tag=='p' and self.block and attrs.get('class')=='parrafo':
                self.capture = self.depth
        def handle_endtag(self,tag):
            if self.capture and ((country=='ES' and tag=='p') or (country=='DE' and tag=='div' and self.depth==self.capture)):
                paragraph = ' '.join(''.join(self.parts).split())
                if paragraph:
                    self.paragraphs.append(paragraph)
                self.parts.clear()
                self.capture = 0
            if tag=='div':
                if self.depth==self.block:
                    self.block = 0
                self.depth -= 1
        def handle_data(self,data):
            if self.capture:
                self.parts.append(data)

    try:
        request = Request(page,headers={'User-Agent':'Dukou-Local/1.0'})
        with urlopen(request,timeout=8) as response:
            raw=response.read(8_000_001)
            if len(raw)>8_000_000:
                raise ValueError('原文过长')
            parser=Paragraphs()
            parser.feed(raw.decode(response.headers.get_content_charset() or 'utf-8',errors='replace'))
        paragraphs=parser.paragraphs
        if fragment=='a97':
            paragraphs=[p for p in paragraphs if p.startswith('j)')]
        if fragment=='a103':
            paragraphs=[p for p in paragraphs if p.startswith('c)')]
        if not paragraphs:
            raise ValueError('未定位到对应条文')
    except (OSError,ValueError):
        return dict(status='unavailable',url=url,message='这次未能读取该条正文。可打开官方链接核对。')
    return dict(status='fetched',article=title,url=url,excerpt='\n'.join(paragraphs)[:1500],
                fetched=datetime.now(timezone.utc).isoformat(timespec='seconds'))
