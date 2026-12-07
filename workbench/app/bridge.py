"""Local mailbox shared by the browser server and Kanshan's MCP process."""
import json
import os
import re
from pathlib import Path
import secrets
import sqlite3
import time
from contextlib import contextmanager
import route_match
import project_chat

BASE = Path(__file__).resolve().parents[1]
DB = Path(os.environ.get('DUKOU_DB', BASE / '.dukou' / 'mailbox.db'))
LEASE = 240

@contextmanager
def store():
    DB.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB), timeout=8)
    conn.row_factory = sqlite3.Row
    try:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS chats (code TEXT PRIMARY KEY, heartbeat REAL DEFAULT 0);
            CREATE TABLE IF NOT EXISTS industry_projects (code TEXT PRIMARY KEY);
            CREATE TABLE IF NOT EXISTS turns (
                id INTEGER PRIMARY KEY, code TEXT NOT NULL, nonce TEXT NOT NULL,
                question TEXT NOT NULL, lease TEXT, expires REAL DEFAULT 0, answer TEXT,
                sources TEXT DEFAULT '[]', evidence TEXT DEFAULT '[]', query TEXT DEFAULT '',
                UNIQUE(code,nonce));
            CREATE TABLE IF NOT EXISTS industry_context (turn_id INTEGER PRIMARY KEY, root_id INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS search_history (turn_id INTEGER NOT NULL, query TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS turn_presentations (
                turn_id INTEGER PRIMARY KEY, display_json TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS project_messages (
                turn_id INTEGER PRIMARY KEY, page TEXT NOT NULL, parent_turn INTEGER,
                note_index INTEGER, search_error INTEGER DEFAULT 0, direction TEXT DEFAULT '');
        """)
        conn.execute('BEGIN IMMEDIATE')
        yield conn
        conn.commit()
    finally:
        conn.close()

def create(industry=False):
    code = secrets.token_hex(6)
    with store() as conn:
        conn.execute('INSERT INTO chats(code) VALUES (?)', (code,))
        if industry:
            conn.execute('INSERT INTO industry_projects VALUES (?)',(code,))
    return code

def chat(conn, code):
    row = conn.execute('SELECT * FROM chats WHERE code=?', (code,)).fetchone()
    if not row:
        raise ValueError('会话码无效，请复制当前网页上的连接指令。')
    return row

def focus_note(conn, code, parent, index, page):
    if type(parent) is not int or type(index) is not int or index < 0:
        raise ValueError('追问条目无效。')
    row = conn.execute('SELECT answer,question,sources FROM turns WHERE code=? AND id=? AND answer IS NOT NULL',(code,parent)).fetchone()
    try:
        note = json.loads(row['answer'])['notes'][index]
        if note['topic'] != page:
            raise ValueError('条目属于另一个专题。')
    except (IndexError, KeyError, TypeError, json.JSONDecodeError):
        raise ValueError('这个项目没有该条目。') from None
    return dict(note=note, user_message=row['question'], sources=json.loads(row['sources']))

def add(code, nonce, question, page=None, parent=None, index=None, direction='', industry_root=None):
    if not isinstance(question, str) or not 1 <= len(question.strip()) <= 1600:
        raise ValueError('消息长度须为 1 到 1600 个字符。')
    if not isinstance(nonce, str) or not 1 <= len(nonce) <= 80:
        raise ValueError('消息编号无效。')
    with store() as conn:
        chat(conn, code)
        existing=conn.execute('SELECT id FROM turns WHERE code=? AND nonce=?',(code,nonce)).fetchone()
        if existing:
            return existing['id']
        if conn.execute('SELECT 1 FROM turns WHERE code=? AND answer IS NULL', (code,)).fetchone():
            raise ValueError('上一条消息还在等待回复。')
        if page is not None and page not in ('home', *project_chat.TOPICS):
            raise ValueError('专题不存在。')
        if parent is not None or index is not None:
            focus_note(conn, code, parent, index, page)
        if not isinstance(direction,str) or len(direction)>240:
            raise ValueError('探索方向无效。')
        if industry_root is not None or parent is not None:
            records=industry_history(conn,code)
            assignments={r['id']:r['root'] for r in records}
            if industry_root is None:
                industry_root=assignments.get(parent)
            if type(industry_root) is not int or industry_root not in assignments.values() or (parent is not None and assignments.get(parent)!=industry_root):
                raise ValueError('所选行业与这条消息不匹配。')
        turn = conn.execute('INSERT INTO turns(code,nonce,question) VALUES(?,?,?)',(code,nonce,question.strip()))
        if page:
            conn.execute('INSERT INTO project_messages(turn_id,page,parent_turn,note_index,direction) VALUES(?,?,?,?,?)',(turn.lastrowid,page,parent,index,direction))

        if industry_root is not None:
            conn.execute('INSERT INTO industry_context VALUES(?,?)',(turn.lastrowid,industry_root))
        return turn.lastrowid

def industry_history(conn,code,through=None):
    # Reconstruct older projects from their saved plans. A newer message may
    # explicitly continue an earlier industry, independent of its position.
    rows=conn.execute('''SELECT t.id,t.question,t.answer,t.query,p.page,c.root_id,
        json_extract(v.display_json,'$.exploration.industry') AS display_name
        FROM turns t LEFT JOIN project_messages p ON p.turn_id=t.id
        LEFT JOIN industry_context c ON c.turn_id=t.id
        LEFT JOIN turn_presentations v ON v.turn_id=t.id
        WHERE t.code=? AND (? IS NULL OR t.id<=?) ORDER BY t.id''',(code,through,through))
    result=[]; names={}; roots={}; previous=None
    for row in rows:
        item=dict(row)
        try:
            answer=json.loads(item['answer'] or '{}')
        except ValueError:
            answer={}
        if not isinstance(answer,dict): answer={}
        name=(answer.get('exploration') or {}).get('industry') or item['display_name']
        root=item['root_id'] or (previous['root'] if previous else item['id'])
        if name:
            key=project_chat.industry_key(re.split(r'[（(]',name,1)[0])
            if key in roots:
                root=roots[key]
            else:
                if root in names:
                    root=item['id']
                roots[key]=root;names[root]=name
            if previous and previous.get('candidate') and project_chat.confirms_sector_switch(item['question'],previous['candidate']) and project_chat.industry_key(previous['candidate']) in project_chat.industry_key(name):
                previous['root']=root
        item.update(root=root,candidate=answer.get('switch_confirmation'))
        result.append(item);previous=item
    for item in result:
        item['industryName']=names.get(item['root'],'')
    return result

def scoped_history(conn,row):
    records=industry_history(conn,row['code'],row['id'])
    return [r for r in records if r['root']==records[-1]['root']]

def public_source(ref, item):
    return dict(ref=ref, **{key:item.get(key) or '' for key in ('Title','AuthorName','Url')})

def displayed_sources(row):
    sources = json.loads(row['sources'])
    audit = dict(restoredInView=[], unavailable=[])
    if not row['page'] or not row['answer']:
        return sources, audit
    try:
        reply = json.loads(row['answer'])['reply']
    except (ValueError, TypeError, KeyError):
        return sources, audit
    if not isinstance(reply,str):
        return sources, audit
    missing = project_chat.reply_references(reply) - {s['ref'] for s in sources}
    if missing:
        evidence = json.loads(row['evidence'])
        for ref in sorted(missing):
            if 1<=ref<=len(evidence) and project_chat.is_zhihu_record(evidence[ref-1]):
                sources.append(public_source(ref,evidence[ref-1]))
                audit['restoredInView'].append(ref)
            else:
                audit['unavailable'].append(ref)
    return sources, audit

def state(code):
    with store() as conn:
        info = chat(conn, code)
        queries = {}
        for search in conn.execute('SELECT h.turn_id,h.query FROM search_history h JOIN turns t ON t.id=h.turn_id WHERE t.code=? ORDER BY h.rowid', (code,)):
            queries.setdefault(search['turn_id'], []).append(search['query'])
        groups={r['id']:r for r in industry_history(conn,code)}
        turns = []
        for row in conn.execute('SELECT t.*,p.page,p.parent_turn,p.note_index,v.display_json FROM turns t LEFT JOIN project_messages p ON p.turn_id=t.id LEFT JOIN turn_presentations v ON v.turn_id=t.id WHERE code=? ORDER BY id', (code,)):
            sources, audit = displayed_sources(row)
            turns.append(dict(id=row['id'],industryRoot=groups[row['id']]['root'],industryName=groups[row['id']]['industryName'],page=row['page'],parent=row['parent_turn'],index=row['note_index'],question=row['question'],answer=row['answer'],sources=sources,citationAudit=audit,
                              display=json.loads(row['display_json'] or '{}'),query=row['query'],queries=queries.get(row['id'],[]),working=row['expires']>time.time()))
        return dict(turns=turns, industry=bool(conn.execute('SELECT 1 FROM industry_projects WHERE code=?',(code,)).fetchone()), listening=info['heartbeat']>time.time()-5)

def purpose(conn, row, records=None):
    question = row['question']
    current = project_chat.explicit_purpose(question)
    previous = None
    changed_industry = None
    confirmed = None
    history = (r for r in reversed(records[:-1]) if r['page'] and r['answer']) if records is not None else conn.execute("SELECT t.answer,t.question FROM turns t JOIN project_messages p ON p.turn_id=t.id WHERE t.code=? AND t.id<? AND t.answer IS NOT NULL ORDER BY t.id DESC", (row['code'],row['id']))
    for index, record in enumerate(history):
        answer = json.loads(record['answer'])
        if index == 0 and answer.get('status') == 'clarify':
            candidate = answer.get('switch_confirmation')
            if candidate and project_chat.confirms_sector_switch(question, candidate):
                confirmed = candidate
                current = 'learn'
            elif not candidate:
                current = current or project_chat.clarify_choice(question, answer.get('reply',''))
            if not current:
                earlier = project_chat.explicit_purpose(record['question'])
                if earlier in ('learn','career','business'):
                    current = earlier
        plan = answer.get('exploration')
        if plan:
            previous = plan.get('mode')
            if previous == 'learn' and current in ('learn',None):
                requested = confirmed or project_chat.named_industry_request(question)
                if not requested and project_chat.possible_sector_switch(question):
                    return 'clarify_switch', False, None
                if requested:
                    known = [plan.get('industry') or '', project_chat.named_industry_request(record['question']) or '']
                    key = project_chat.industry_key(requested)
                    if not any(key == project_chat.industry_key(name) for name in known):
                        changed_industry = requested
            break
    if not current and not previous and conn.execute('SELECT 1 FROM industry_projects WHERE code=?',(row['code'],)).fetchone():
        return ('clarify' if project_chat.ambiguous_industry(question) else 'uncertain'), False, None
    if not previous and question.strip('。！？?！ ') in ('我想了解一个行业','我想了解行业','想了解一个行业','我想入行','想做生意'):
        return 'clarify_topic', False, None
    return current or previous, bool(changed_industry or (current and current != previous)), changed_industry


def receive(code):
    deadline = time.monotonic()+20
    while True:
        with store() as conn:
            chat(conn, code)
            now=time.time()
            conn.execute('UPDATE chats SET heartbeat=? WHERE code=?',(now,code))
            row=conn.execute('SELECT * FROM turns WHERE code=? AND answer IS NULL AND expires<=? ORDER BY id LIMIT 1',(code,now)).fetchone()
            if row:
                ticket=secrets.token_urlsafe(18)
                conn.execute('UPDATE turns SET lease=?, expires=? WHERE id=?',(ticket,now+LEASE,row['id']))
                records=scoped_history(conn,row)
                past=[dict(question=r['question'],answer=r['answer']) for r in records[:-1][-8:]]
                result=dict(ticket=ticket,history=past,message=row['question'])
                meta=conn.execute('SELECT * FROM project_messages WHERE turn_id=?',(row['id'],)).fetchone()
                if meta:
                    result.update(page=meta['page'], reply_contract=project_chat.GUIDE,
                                  selected_direction=meta['direction'], user_messages=user_messages(conn,row,records))
                    mode, need_plan, changed_industry = purpose(conn,row,records)
                    if changed_industry:
                        result['history']=[]
                        result['user_messages']=switch_messages(records)
                    if mode:
                        result.update(purpose=mode, new_plan=need_plan)
                        if mode == 'learn' and not need_plan and project_chat.asks_about_companies(row['question']):
                            result['reply_contract'] = project_chat.BRAND_GUIDE
                        elif mode == 'learn':
                            result['reply_contract'] = project_chat.LEARN_GUIDE
                            if need_plan:
                                result['answer_template'] = project_chat.learn_template()
                                if changed_industry:
                                    result['industry_focus'] = changed_industry
                                    result['answer_template']['exploration']['industry'] = changed_industry
                                    result['reply_contract'] += ' 用户已明确更换行业；按 industry_focus 的原名重新检索并建图，之前的公司、原帖和环节不能当作本轮依据。'
                        elif mode == 'clarify_switch':
                            candidate = project_chat.possible_sector_switch(row['question'])
                            result['reply_contract'] = ('只问一个是非问题，确认用户是否想换到“'+candidate+'”这个行业。'
                                '给肯定或否定回答留口，不要问二选一。用 dukou_reply 回传 status=clarify、notes=[]、refs=[]，不用检索。')
                        elif mode == 'clarify_topic':
                            result['reply_contract'] = '用户尚未说出行业名。用 dukou_reply 只问想看哪个行业，status=clarify、notes=[]、refs=[]。'
                        elif mode == 'clarify':
                            result['reply_contract'] = project_chat.CLARIFY_GUIDE
                        elif mode == 'uncertain':
                            result['reply_contract'] = project_chat.PURPOSE_GUIDE + '\n' + project_chat.GUIDE
                    if meta['parent_turn'] is not None:
                        result['focused_note']=focus_note(conn,code,meta['parent_turn'],meta['note_index'],meta['page'])
                elif row['question'].startswith(route_match.PREFIX):
                    result['reply_contract']=route_match.GUIDE
                if 'reply_contract' in result:
                    result['answer_size_hint'] = '整份 answer（正文、资料条目、引用等字段合计）的 JSON 限 7000 字符。简洁作答，条目保留必要的证据。'
                return result
        if time.monotonic()>=deadline:
            return dict(idle=True, instruction='暂时没有新消息。结束本次值守；稍后可用相同连接指令再接入。')
        time.sleep(.5)

def ticket_row(conn,ticket):
    row=conn.execute('SELECT * FROM turns WHERE lease=?',(ticket,)).fetchone()
    if not row:
        raise ValueError('此消息已经由新任务接手，请重新领取。')
    return row

def evidence(ticket,query,rows):
    with store() as conn:
        row=ticket_row(conn,ticket)
        if row['answer'] is not None:
            raise ValueError('此消息已回复。')
        all_rows=json.loads(row['evidence'])
        found=[]
        for item in rows:
            if not item.get('Url'): continue
            idx=next((n for n,r in enumerate(all_rows) if r['Url']==item['Url']),None)
            if idx is None:
                idx=len(all_rows)
                all_rows.append(item)
            found.append(dict(ref=idx+1,**item))
        conn.execute('INSERT INTO search_history VALUES (?,?)',(row['id'],query))
        conn.execute('UPDATE turns SET query=?,evidence=?,expires=? WHERE id=?',(query,json.dumps(all_rows,ensure_ascii=False),time.time()+LEASE,row['id']))
    return found

def switch_messages(records):
    if len(records)>1 and records[-2].get('candidate') and project_chat.confirms_sector_switch(records[-1]['question'],records[-2]['candidate']):
        return [r['question'] for r in records[-2:]]
    return [records[-1]['question']]

def user_messages(conn,row,records=None):
    messages = []
    for item in records if records is not None else scoped_history(conn,row):
        q=item['question']
        if not item['page'] and q.startswith('【渡口·') and '】\n' in q:
            q=q.split('】\n',1)[1].split('\n（当前选定探索方向：',1)[0]
        messages.append(q)
    return messages

def search_failed(ticket):
    with store() as conn:
        row=ticket_row(conn,ticket)
        conn.execute('UPDATE project_messages SET search_error=1 WHERE turn_id=?',(row['id'],))

def finish(ticket,answer,references):
    if not isinstance(answer,str) or not 1<=len(answer.strip())<=7000:
        raise ValueError('回复应为 1 到 7000 字的字符串。')
    if references is not None and (not isinstance(references,list) or any(type(i) is not int for i in references)):
        raise ValueError('refs 必须是整数数组，例如 [1, 3]；项目回复也可省略，由实际引用生成。')
    with store() as conn:
        row=ticket_row(conn,ticket)
        if row['answer'] is not None: return {'delivered':True}
        items=json.loads(row['evidence'])
        meta=conn.execute('SELECT * FROM project_messages WHERE turn_id=?',(row['id'],)).fetchone()
        if meta:
            records=scoped_history(conn,row)
            mode, need_plan, changed_industry = purpose(conn,row,records)
            answer=project_chat.materialize(answer,row['question'],mode)
            texts=switch_messages(records) if changed_industry else user_messages(conn,row,records)
            prior_search=not changed_industry and any(r['query'] for r in records[:-1])
            used=project_chat.validate(answer,references,items,bool(row['query']),texts,meta['page'],not prior_search,meta['search_error'],mode,need_plan,check_companies=(mode=='learn' and need_plan))
            references = list(dict.fromkeys([*(references or []), *used]))
            data=json.loads(answer)
            supplied_confirmation = 'switch_confirmation' in data
            data.pop('switch_confirmation', None)
            if mode == 'clarify_switch':
                data['switch_confirmation'] = project_chat.possible_sector_switch(row['question'])
            if mode == 'clarify_switch' or supplied_confirmation:
                answer = json.dumps(data,ensure_ascii=False)
            if changed_industry and data['status']=='answered':
                if project_chat.industry_key(changed_industry) not in project_chat.industry_key(data['exploration']['industry']):
                    raise ValueError('用户已切换行业；exploration.industry 请包括本轮点名的行业“'+changed_industry+'”。')
            if data['status']=='answered' and not data.get('exploration') and conn.execute('SELECT 1 FROM industry_projects WHERE code=?',(row['code'],)).fetchone():
                if not any(json.loads(r['answer']).get('exploration') for r in records[:-1] if r['page'] and r['answer']):
                    raise ValueError('第一次整理行业资料时，请附 exploration，包含 mode、industry、用户原话 goal 及 steps。')
        elif references is None or len(references)>5:
            raise ValueError('旧版问答请提供最多五个来源编号。')
        elif row['question'].startswith(route_match.PREFIX):
            route_match.validate(answer,references,items,bool(row['query']))
        elif len(answer.strip())>650:
            raise ValueError('请精简回答到 650 字以内。')
        refs=[]
        for i in dict.fromkeys(references):
            if type(i) is not int or not 1<=i<=len(items):
                raise ValueError('只能引用本轮搜索返回的原帖编号。')
            refs.append(public_source(i,items[i-1]))
        conn.execute('UPDATE turns SET answer=?,sources=?,expires=0 WHERE id=?',(answer.strip(),json.dumps(refs,ensure_ascii=False),row['id']))
    return {'delivered':True,'next':'回复已显示在网页；如果本次轮数还有剩余，立即再次调用 dukou_receive 等下一条。'}
