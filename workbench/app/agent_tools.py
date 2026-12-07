import json
from bridge import receive, evidence, finish

def tool(name,description,fields,required):
    return dict(name=name,description=description,inputSchema=dict(type='object',properties=fields,required=required))

string={'type':'string'}
TOOLS=[
    tool('dukou_receive','从本地渡口网页接收一条用户消息和历史。最多等20秒。返回 ticket 后必须用 dukou_reply 回传。',{'code':string},['code']),
    tool('dukou_search','按本轮用户处境查知乎原帖，保存原始来源供网页显示。',{'ticket':string,'query':string},['ticket','query']),
    tool('dukou_law','查已核对的西班牙或德国退货法律原文索引。country 用 ES/DE，buyer 用 trade/consumer，stage 用 sale/after。如需现场从官方站读取原文，传 article（条目序号，从 1 开始）。只在用户明确给出条件时选取。',{'country':string,'buyer':string,'stage':string,'article':{'type':'integer','minimum':1}},['country','buyer','stage']),
    tool('dukou_reply','把中文追问或回答显示在用户网页；项目回复可省略 refs，由已核对的 case.ref 和 source.ref 自动生成。',{'ticket':string,'answer':{'description':'新版直接传 JSON 对象，旧版可传字符串。','anyOf':[{'type':'object'},string]},'refs':{'type':'array','items':{'type':'integer'}}},['ticket','answer'])
]

def dispatch(name,args,search):
    if name=='dukou_law':
        from national_law import lookup, read_article
        if 'article' in args:
            return read_article(args['country'],args['buyer'],args['stage'],args['article'])
        return lookup(args['country'],args['buyer'],args['stage'])
    if name=='dukou_receive': return receive(args['code'])
    if name=='dukou_reply':
        answer=args['answer']
        if isinstance(answer,dict):
            answer=json.dumps(answer,ensure_ascii=False,separators=(',',':'))
        return finish(args['ticket'],answer,args.get('refs'))
    if name=='dukou_search':
        from bridge import store,ticket_row,user_messages,purpose
        from project_chat import check_search, industry_key
        with store() as conn:
            row=ticket_row(conn,args['ticket'])
            if conn.execute('SELECT 1 FROM project_messages WHERE turn_id=?',(row['id'],)).fetchone():
                from bridge import scoped_history, switch_messages
                records=scoped_history(conn,row)
                mode, new_plan, changed_industry = purpose(conn,row,records)
                check_search(args['query'],switch_messages(records) if changed_industry else user_messages(conn,row,records),mode,overview_first=new_plan and not row['query'])
                if changed_industry and not row['query'] and industry_key(changed_industry) not in industry_key(args['query']):
                    raise ValueError('本轮已经换行业，首次概览请在检索词中写入“'+changed_industry+'”。')
        try:
            result=search(args['query'])
        except Exception:
            from bridge import search_failed
            search_failed(args['ticket'])
            raise
        rows=json.loads(result['content'][0]['text'])
        return evidence(args['ticket'],args['query'],rows)
    raise KeyError(name)
