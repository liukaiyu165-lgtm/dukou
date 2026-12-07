"""Validate a normal receive/search/reply round against a temporary mailbox."""
import json
import os
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))

with TemporaryDirectory() as tmp:
    path = Path(tmp)/'fixture.db'
    os.environ['DUKOU_DB'] = str(path)
    import agent_tools
    import bridge
    import project_chat

    assert project_chat.reply_references('原帖 1、2和3，2025 年有3家门店（原帖4/5）；上轮原帖12提到3个渠道。') == {1,2,3,4,5}
    samples = [dict(Title='测试资料'+str(i), AuthorName='样本', Url=f'https://www.zhihu.com/question/2/answer/{i}',
                    excerpt='样本出版社的材料到达后验收人员将其交给制作人员。') for i in range(1,7)]
    c = bridge.create(industry=True)
    question = '我想了解一下出版行业。'
    bridge.add(c,'first',question,'home')
    got = bridge.receive(c)
    assert got['answer_template']['notes'][0]['kind']=='转述案例'
    t = got['ticket']
    agent_tools.dispatch('dukou_search',dict(ticket=t,query='出版行业 产业链 分工'),
                         lambda q:{'content':[{'text':json.dumps(samples)}]})
    plan=dict(industry='出版',steps=[
        dict(name='组稿',roles=['编辑'],question='谁参与选题？',handoff='编辑向制作方移交文稿。'),
        dict(name='制作',roles=['制作人员'],question='谁校对？',handoff='制作人员移交校样。')])
    event=dict(kind='转述案例',title='样本交接',body='个案。',step=2,
               case=dict(ref=1,quote='验收人员将其交给制作人员',action='检查并交接',result='收件',gap='仅为一个项目'))
    market=dict(kind='行业资料',company='样本出版社',title='市场资料',body='仅用于回归检查。',step=1,
                source=dict(ref=2,quote='样本出版社的材料到达后验收'))
    data=dict(status='answered',reply='样本出版社的交接见原帖1及原帖 3、4、5、6。',exploration=plan,notes=[event,market])
    def deliver(answer, **extra):
        return agent_tools.dispatch('dukou_reply',dict(ticket=t,answer=answer,**extra),None)
    def rejected(answer, **extra):
        try:
            deliver(answer, **extra)
        except ValueError:
            return
        raise AssertionError('invalid receipt accepted')
    rejected(dict(data,reply='原帖 9。'))
    rejected(dict(data,notes=[dict(event,step=7),market]))
    bad=dict(event,case=dict(event['case'],quote='伪造出来的逐字原话'))
    rejected(dict(data,notes=[bad,market]))
    bad=dict(event,case=dict(event['case'],voice='作者亲历'))
    rejected(dict(data,notes=[bad,market]))
    rejected(dict(data,notes=[event,dict(market,source=None)]))
    rejected(data,refs=[1])
    rejected(data,refs=[1,2,3,4,5,6,7])
    rejected(dict(data,notes=[event,dict(market,company='未被该原帖提及的机构')]))
    rejected(dict(data,reply='部分有依据，见原帖1。'))
    tip = dict(lessonStage='制作',lessonType='作者的提醒',lesson='核对材料是否完成交接。',
               lessonQuote='验收人员将其交给制作人员',lessonResult='测试材料仅记录交接，没有记录返工。',
               lessonCheck='接收方是否确认收件？')
    rejected(dict(data,notes=[dict(event,view=dict(tip,lessonQuote='原文没有这一句话')),market]))
    rejected(dict(data,notes=[dict(event,view=dict(tip,lessonStage='组稿')),market]))
    deliver(dict(data,notes=[dict(event,view=tip),market]))
    result=bridge.state(c)['turns'][0]
    assert json.loads(result['answer'])['notes'][0]['view']['lessonCheck']==tip['lessonCheck']
    assert len(result['sources'])==6
    stored=json.loads(result['answer'])
    assert stored['exploration']['goal']==question and stored['exploration']['mode']=='learn'
    event,market=stored['notes']
    assert (event['topic'], event['kind'], event['case']['voice'], event['view']['stages'],event['anchor']) == ('stories','转述案例','转述案例',['制作'],question)
    assert market['topic']=='buyers' and market['kind']=='行业资料'

    # Model an older archive with a missing public source and a nonexistent old ref.
    with sqlite3.connect(path) as db:
        old=json.dumps(dict(stored,reply='原帖1、2、3，原帖 8。'),ensure_ascii=False)
        original=json.dumps(result['sources'][:1],ensure_ascii=False)
        db.execute('UPDATE turns SET answer=?,sources=? WHERE code=?',(old,original,c))
    viewed=bridge.state(c)['turns'][0]
    assert [s['ref'] for s in viewed['sources']]==[1,2,3]
    assert viewed['citationAudit']==dict(restoredInView=[2,3],unavailable=[8])
    with sqlite3.connect(path) as db:
        assert db.execute('SELECT answer,sources FROM turns WHERE code=?',(c,)).fetchone()==(old,original)

    # Different domain, no organization named in this isolated source.
    c = bridge.create(industry=True)
    question = '我想了解一下京剧演出行业。'
    bridge.add(c,'first',question,'home')
    got = bridge.receive(c)
    assert got['purpose']=='learn'
    t = got['ticket']
    excerpt = '我把下场门的换场时间抄给舞台监督，正式演出前又走台核对了一次。'
    opera = dict(Title='排练样本', AuthorName='测试作者', Url='https://www.zhihu.com/question/3/answer/1', excerpt=excerpt)
    agent_tools.dispatch('dukou_search',dict(ticket=t,query='京剧演出 价值链 舞台岗位分工'),
                         lambda q:{'content':[{'text':json.dumps([opera])}]})
    stages = dict(industry='京剧演出',steps=[
        dict(name='排练',roles=['后台人员','舞台监督'],question='换场时间交给谁？',handoff='后台人员把换场时间交给舞台监督。'),
        dict(name='走台',roles=['舞台监督'],question='谁核对换场？',handoff='舞台监督组织走台核对。')])
    case = dict(kind='作者亲历',title='换场时间交接',body='该作者的单次走台记录。',step=1,
                case=dict(ref=1,quote='我把下场门的换场时间抄给舞台监督',action='移交换场时间',result='演出前走台核对',gap='仅据该人本次描述'))
    missing = '现有片段没有剧团或剧场名称，无法举出有出处的代表机构。'
    answer = dict(status='answered',exploration=stages,reply='原帖 1 的后台人员把换场时间交给舞台监督。'+missing,
                  companies_gap=missing,notes=[case])
    rejected(dict(answer,companies_gap='这句话没有出现在回复里'))
    rejected(dict(answer,notes=[case,dict(kind='行业资料',topic='rules',title='市场情况',body='隔离测试',source=dict(ref=1,quote=excerpt))]))
    rejected(dict(answer,notes=[case,dict(kind='行业资料',title='市场情况',body='没有来源的市场推断。')]))
    deliver(answer)
    saved = bridge.state(c)['turns'][0]
    stored=json.loads(saved['answer'])
    assert [s['ref'] for s in saved['sources']]==[1]
    assert stored['companies_gap']==missing and stored['notes'][0]['case']['voice']=='作者亲历'

    bridge.add(c,'client','如果剧团接了咖啡行业客户的合作，后台怎么配合？','home')
    got=bridge.receive(c)
    assert got['purpose']=='learn' and not got['new_plan']
    t=got['ticket']
    agent_tools.dispatch('dukou_search',dict(ticket=t,query='京剧演出 企业合作'),
                         lambda q:{'content':[{'text':'[]'}]})
    deliver(dict(status='gap',reply='本轮检索未见配合过程。',notes=[]))
    bridge.add(c,'switch','现在换个行业，我想了解一下出版行业。','home')
    got=bridge.receive(c)
    assert got['purpose']=='learn' and got['new_plan'] and got['industry_focus']=='出版'
    assert 'answer_template' in got

    t=got['ticket']
    calls=[]
    def publishing_search(query):
        calls.append(query)
        return {'content':[{'text':json.dumps(samples)}]}
    try:
        agent_tools.dispatch('dukou_search',dict(ticket=t,query='京剧演出 价值链'),publishing_search)
    except ValueError: pass
    else: raise AssertionError('reused previous industry')
    assert calls==[]
    agent_tools.dispatch('dukou_search',dict(ticket=t,query='出版行业 价值链'),publishing_search)
    rejected(dict(data,exploration=dict(plan,industry='京剧演出')))
    deliver(data)
    project = bridge.state(c)['turns']
    assert [json.loads(v['answer']).get('exploration',{}).get('industry') for v in project]==['京剧演出',None,'出版']
    for text, expected in [('换成咖啡。','咖啡'),('换成动画制作。','动画制作'),('换成树脂。',None),('换成注塑工艺。',None),('那咖啡呢？',None),('换成咖啡，比一下成本。',None)]:
        assert project_chat.named_industry_request(text) == expected
    for subject in ('半导体','新能源汽车','光伏','海洋测绘'):
        assert project_chat.possible_sector_switch('改聊'+subject+'。') == subject
    for q in ('换成树脂。','换成注塑工艺。','那头部品牌呢？','换成咖啡，比一下成本。'):
        assert project_chat.possible_sector_switch(q) is None
    bridge.add(c,'tentative','那咖啡呢？','home')
    got=bridge.receive(c)
    assert got['purpose']=='clarify_switch' and not got['new_plan']
    t=got['ticket']
    deliver(dict(status='clarify',reply='你是想换到咖啡行业吗？',notes=[]))
    bridge.add(c,'decline','不换，还是看出版。','home')
    got=bridge.receive(c)
    assert got['purpose']=='learn' and not got['new_plan'] and 'industry_focus' not in got
    t=got['ticket']
    agent_tools.dispatch('dukou_search',dict(ticket=t,query='出版行业 岗位'),publishing_search)
    deliver(dict(status='gap',reply='现有材料不足。',notes=[]))
    bridge.add(c,'unlisted','换成海洋测绘。','home')
    got=bridge.receive(c)
    assert got['purpose']=='clarify_switch'
    t=got['ticket']
    deliver(dict(status='clarify',reply='你想换到海洋测绘这个行业吗？',notes=[]))
    bridge.add(c,'confirm','对。','home')
    got=bridge.receive(c)
    assert got['purpose']=='learn' and got['industry_focus']=='海洋测绘' and got['new_plan']
    assert project_chat.named_industry_request('换个行业，看看咖啡。')=='咖啡'
    assert project_chat.named_industry_request('我想了解一下3D打印行业，有哪些环节？')=='3D打印'
    assert project_chat.named_industry_request('我想了解一下客户的餐饮行业。') is None
    assert project_chat.named_industry_request('想看行业里有哪些咖啡品牌？') is None

    # Returning to an earlier industry keeps its questions and evidence context.
    folders=bridge.create(industry=True)
    topic_ids=[]
    for subject in ('造纸','缝纫'):
        new_id=bridge.add(folders,subject,'我想了解'+subject+'行业。','home')
        with bridge.store() as conn:
            conn.execute('UPDATE turns SET answer=? WHERE id=?',(json.dumps(dict(status='answered',reply=subject,notes=[],exploration=dict(mode='learn',industry=subject)),ensure_ascii=False),new_id))
        topic_ids.append(new_id)
    follow_id=bridge.add(folders,'return','那头部品牌呢？','home',industry_root=topic_ids[0])
    assert bridge.add(folders,'return','那头部品牌呢？','home',industry_root=topic_ids[0])==follow_id
    selected=bridge.receive(folders)
    assert [r['question'] for r in selected['history']]==['我想了解造纸行业。']
    assert selected['user_messages']==['我想了解造纸行业。','那头部品牌呢？']
    assert [r['industryRoot'] for r in bridge.state(folders)['turns']]==[topic_ids[0],topic_ids[1],topic_ids[0]]
    other=bridge.create(industry=True)
    try:
        bridge.add(other,'wrong','测试','home',industry_root=topic_ids[0])
    except ValueError: pass
    else: raise AssertionError('industry from unrelated project accepted')

print('PASS publishing and opera fixtures: stages, market classification, sourced companies or visible evidence gap, citations and archive recovery')
