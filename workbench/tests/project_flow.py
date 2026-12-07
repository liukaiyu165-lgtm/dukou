import json,sys,tempfile,os
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0,str(Path(__file__).resolve().parents[1] / 'app'))
from tempfile import TemporaryDirectory
with TemporaryDirectory() as tmp:
    os.environ['DUKOU_DB']=str(Path(tmp)/'test.db')
    import bridge,project_chat,agent_tools
    code=bridge.create()
    other=bridge.create()
    q='我英语能谈单，认识两三家工厂，不想压库存。'
    def reject(fn,*args):
        try: fn(*args)
        except ValueError: return
        raise AssertionError('expected rejection')
    def call(name,values):
        return agent_tools.dispatch(name,values,lambda q: {'content':[{'text':json.dumps([dict(Url='https://www.zhihu.com/question/123/answer/456',Title='示例',AuthorName='示例',excerpt='他们接到订单才安排生产')])}]})
    with ThreadPoolExecutor(2) as workers:
        list(workers.map(lambda _:bridge.add(code,'n',q,'home'),range(2)))
    m=bridge.receive(code); ticket=m['ticket']; assert m['user_messages']==[q] and len(bridge.state(code)['turns'])==1
    reject(bridge.add,code,'another','新问题','home')
    for bad in ('有老客户 外贸接单','没有客户 外贸','零客户做外贸'):
        reject(call,'dukou_search',dict(ticket=ticket,query=bad))
    project_chat.check_search('没有客户 外贸',['我没有客户'])
    call('dukou_search',dict(ticket=ticket,query='认识工厂 外贸 接单'))
    case=dict(ref=1,quote='接到订单才安排生产',voice='转述案例',action='示例公司按单生产',result='原帖未交代',gap='产品未知')
    note=dict(topic='route',kind='方向建议',title='按单生产',body='确认工厂接单条件',anchor='认识两三家工厂',case=case)
    packet=dict(reply='可以先确认一家工厂的小单条件。',status='answered',notes=[note,dict(note,topic='stories',kind='转述案例')])
    def reply(obj,refs=[1]):return call('dukou_reply',dict(ticket=ticket,answer=obj,refs=refs))
    reject(reply,dict(packet,reply='联系你的老客户。'))
    reject(reply,dict(packet,notes=[dict(note,anchor='有老客户')]))
    reject(reply,dict(packet,notes=[dict(note,case=dict(case,quote='一段不存在的引文'))]))
    reject(reply,dict(packet,notes=[dict(note,topic='stories',kind='作者亲历')]))
    reject(reply,packet,[])
    reply(packet);reply(packet)
    turn=bridge.state(code)['turns'][0]
    reject(bridge.add,other,'n','追问','route',turn['id'],0)
    reject(bridge.add,code,'x','追问','buyers',turn['id'],0)
    for i in range(10):
        bridge.add(code,str(i),'补充'+str(i),'buyers')
        got=bridge.receive(code); bridge.finish(got['ticket'],json.dumps(dict(status='clarify',reply='请补充买家类型。',notes=[])),[])
    bridge.add(code,'f','就这条继续','route',turn['id'],0)
    m=bridge.receive(code);assert m['focused_note']['note']['title']=='按单生产' and m['focused_note']['sources'][0]['ref']==1
    assert q in m['user_messages'] and len(m['history'])==8
    assert not bridge.state(other)['turns']
    print('PASS search assumptions, reference/quote and voice validation, object reply, duplicate/concurrent send, cross-project isolation, selected note after 10 rounds')
