import json, tempfile, os, sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1] / 'app'))
with tempfile.TemporaryDirectory() as d:
    os.environ['DUKOU_DB']=str(Path(d)/'mail.db')
    import bridge
    c=bridge.create(industry=True)
    assert bridge.state(c)['industry']
    q='我想了解礼品采购岗位'
    bridge.add(c,'n',q,'home')
    u=bridge.receive(c)
    assert 'career' in u['reply_contract']
    bridge.evidence(u['ticket'],'礼品采购 工作内容',[])
    note=dict(kind='访谈线索',topic='buyers',title='采购岗位',body='向实际从业者了解工作。',anchor=q)
    reply=dict(reply='先了解这份工作。',notes=[note],status='answered')
    def deliver():
        bridge.finish(u['ticket'],json.dumps(reply,ensure_ascii=False),[])
    try:deliver()
    except ValueError as e:assert 'exploration' in str(e)
    else:raise AssertionError('missing plan')
    reply['exploration']=dict(mode='career',industry='礼品采购',goal='用户没有说过',steps=[dict(name='了解岗位',question='谁负责询价？'),dict(name='试做任务',question='怎么对照报价？')])
    try:deliver()
    except ValueError as e:assert '逐字' in str(e)
    else:raise AssertionError('unanchored goal')
    reply['exploration']['goal']=q
    deliver()
    bridge.add(c,'f','带我看看怎么准备访谈。','home')
    u=bridge.receive(c)
    del reply['exploration']
    deliver()
    assert len(bridge.state(c)['turns'])==2
    import agent_tools, project_chat
    for text,expected in [
        ('我想了解一下3d打印行业。','learn'),('我想了解奶茶行业里的创业者怎么分工。','learn'),
        ('我不想创业，只想了解出版行业。','learn'),('我想试做活动礼品这门生意。','business'),
        ('我考虑入行做采购。','career'),('我本来想创业，但是先了解行业。','learn')]:
        assert project_chat.explicit_purpose(text)==expected, text
    q='我想了解一下家具行业。'
    c=bridge.create(industry=True)
    bridge.add(c,'a',q,'home')
    item=bridge.receive(c)
    assert item['purpose']=='learn' and item['new_plan']
    calls=[]
    def lookup(query):
        calls.append(query)
        return {'content':[{'text':'[]'}]}
    def search(query):
        return agent_tools.dispatch('dukou_search',dict(ticket=item['ticket'],query=query),lookup)
    for query in ('家具行业 创业 起步 经历','家具门店 找客户','单店下单 打包 发货'):
        try: search(query)
        except ValueError: pass
        else: raise AssertionError(query)
    assert calls==[]
    search('家具产业链 上下游参与者')
    search('家具打样 交付 一线经历')
    assert len(calls)==2
    mode='learn'
    old_plan=dict(mode=mode,industry='家具',goal=q,steps=[dict(name='设计',question='谁设计？'),dict(name='交付',question='谁验收？')])
    response=dict(reply='看原帖 1 中的交接。',status='answered',exploration=old_plan,notes=[note])
    def reject_result(message):
        try: bridge.finish(item['ticket'],json.dumps(response,ensure_ascii=False),[1])
        except ValueError as e: assert message in str(e), e
        else: raise AssertionError(message)
    reject_result('roles')
    for step in old_plan['steps']: step['roles']=['设计人员']
    reject_result('handoff')
    for step in old_plan['steps']: step['handoff']='图纸传给后续经办人。'
    reject_result('经历')
    response['status']='gap';response['reply']='未找到实际经历。'
    bridge.finish(item['ticket'],json.dumps(dict(response,notes=[]),ensure_ascii=False),[])
    bridge.add(c,'b','我现在想试做家具这门生意。','home')
    item=bridge.receive(c)
    assert item['purpose']=='business' and item['new_plan']
    c=bridge.create(industry=True)
    bridge.add(c,'a','家具行业。','home')
    item=bridge.receive(c)
    assert item['purpose']=='clarify'
    try: search('家具 开店')
    except ValueError: pass
    else: raise AssertionError('ambiguous search')
    clarification=dict(status='clarify',reply='想先了解行业运作、看看岗位，还是做生意？',notes=[])
    bridge.finish(item['ticket'],json.dumps(clarification,ensure_ascii=False),[])
    bridge.add(c,'b','第一个','home')
    item=bridge.receive(c)
    assert item['purpose']=='learn' and item['new_plan']
    assert project_chat.explicit_purpose('我不确定想入行还是创业。') == 'clarify'
    c=bridge.create(industry=True)
    bridge.add(c,'a','我想了解一个行业。','home')
    item=bridge.receive(c)
    assert item['purpose']=='clarify_topic'
    bridge.finish(item['ticket'],json.dumps(dict(status='clarify',reply='你想了解哪个行业？',notes=[]),ensure_ascii=False),[])
    bridge.add(c,'b','家具。','home')
    item=bridge.receive(c)
    assert item['purpose']=='learn' and item['new_plan']
    assert project_chat.clarify_choice('先看看这行怎么运转',clarification['reply'])=='learn'
    assert project_chat.asks_about_companies('那头部品牌呢？')
    assert not project_chat.asks_about_companies('订单怎么验收？')
    assert '细分市场' in project_chat.LEARN_GUIDE
    c=bridge.create(industry=True)
    bridge.add(c,'initial','家具行业。','home')
    item=bridge.receive(c)
    bridge.finish(item['ticket'],json.dumps(clarification,ensure_ascii=False),[])
    bridge.add(c,'continue','先看看这行怎么运转','home')
    item=bridge.receive(c)
    assert item['purpose']=='learn' and item['new_plan'] and item['user_messages'][0]=='家具行业。'
    # Previously saved plans may contain only step names and questions.
    saved=dict(status='answered',reply='已整理资料。',notes=[],exploration=old_plan)
    for step in saved['exploration']['steps']:
        step.pop('roles',None)
        step.pop('handoff',None)
    with bridge.store() as conn:
        conn.execute('UPDATE turns SET answer=? WHERE code=? AND nonce=?',(json.dumps(saved,ensure_ascii=False),c,'continue'))
    bridge.add(c,'brands','那头部品牌呢？','home')
    item=bridge.receive(c)
    assert item['purpose']=='learn' and not item['new_plan'] and item['reply_contract']==project_chat.BRAND_GUIDE
    assert json.loads(item['history'][-1]['answer'])['exploration']['industry']=='家具'
    print('PASS early routing, search before external call, evidence and step validation, changed purpose, clarification and ordinal reply')
    print('industry format, source goal, follow-up without duplicate plan and archive passed')
