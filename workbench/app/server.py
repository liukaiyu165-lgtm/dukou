from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import json
import os
import re
from bridge import create, add, state
from national_law import catalog, read_article

PORT=int(os.environ.get('DUKOU_PORT', '18637'))
URL=f'http://127.0.0.1:{PORT}'
INDEX=Path(__file__).with_name('index.html')

class Page(BaseHTTPRequestHandler):
    def log_message(self,*args): pass

    def send_value(self,status,value):
        html=isinstance(value,bytes)
        body=value if html else json.dumps(value,ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header('Content-Type',('text/html' if html else 'application/json')+'; charset=utf-8')
        self.send_header('Content-Length',str(len(body)))
        self.send_header('Cache-Control','no-store')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('X-Frame-Options','DENY')
        self.end_headers()
        self.wfile.write(body)

    def local(self):
        return self.headers.get('Host')==f'127.0.0.1:{PORT}'

    def do_GET(self):
        if not self.local(): return self.send_value(403,{'error':'请使用本机地址。'})
        if self.path=='/':
            page=INDEX.read_text(encoding='utf-8').replace('/* NATIONAL_STATUTES */ {}',json.dumps(catalog(),ensure_ascii=True))
            return self.send_value(200,page.encode('utf-8'))
        if self.path=='/health': return self.send_value(200,{'service':'dukou-local-v2'})
        match=re.fullmatch('/api/chat/([a-f0-9]{12})',self.path)
        if match:
            try: return self.send_value(200,state(match[1]))
            except ValueError as e: return self.send_value(404,{'error':str(e)})
        self.send_value(404,{})

    def do_POST(self):
        if not self.local() or self.headers.get('Origin')!=URL or self.headers.get('Content-Type','').split(';')[0]!='application/json':
            return self.send_value(403,{'error':'请从渡口本地网页发送。'})
        try:
            length=int(self.headers.get('Content-Length','0'))
            if not 0<length<=16000: raise ValueError('消息大小不合适。')
            data=json.loads(self.rfile.read(length))
            if not isinstance(data,dict): raise ValueError('无效消息。')
            if self.path=='/api/law/read':
                return self.send_value(200,read_article(data['country'],data['buyer'],data['stage'],data['article']))
            if self.path=='/api/chat':
                return self.send_value(201,{'code':create(industry=True)})
            match=re.fullmatch('/api/chat/([a-f0-9]{12})/send',self.path)
            if not match: return self.send_value(404,{})
            turn_id=add(match[1],data.get('nonce'),data.get('message'),data.get('page'),data.get('parent'),data.get('index'),data.get('direction',''),data.get('industryRoot'))
            return self.send_value(200,{'ok':True,'turnId':turn_id})
        except (ValueError,TypeError,KeyError) as e:
            return self.send_value(400,{'error':str(e)})

if __name__=='__main__':
    print(URL,flush=True)
    ThreadingHTTPServer(('127.0.0.1',PORT),Page).serve_forever()
