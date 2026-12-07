"""Use the locally configured CLI, or the service's dedicated server credential."""
import json
import os
import stat
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

SECRET_FILE = Path(os.getenv('DUKOU_SECRET_FILE', '/etc/dukou-judge/zhihu.secret'))

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args):
        return None

def request(path, body=None):
    if SECRET_FILE.is_symlink() or SECRET_FILE.stat().st_mode & stat.S_IROTH:
        raise RuntimeError('服务凭据文件权限不正确。')
    key=SECRET_FILE.read_text().strip()
    if not key:
        raise RuntimeError('服务尚未配置知乎凭据。')
    headers={'Authorization':'Bearer '+key,'X-Request-Timestamp':str(int(time.time())),'Content-Type':'application/json'}
    data=None if body is None else json.dumps(body,ensure_ascii=False).encode()
    req=urllib.request.Request('https://developer.zhihu.com'+path,data=data,headers=headers)
    with urllib.request.build_opener(NoRedirect).open(req,timeout=50) as response:
        return json.load(response)

def cli(args):
    result=subprocess.run([os.environ['DUKOU_ZHIHU_CLI'],*args,'--timeout','50s'],capture_output=True,timeout=55)
    if result.returncode:
        raise RuntimeError('知乎暂时未返回结果。')
    return json.loads(result.stdout)

def search(query):
    if os.getenv('DUKOU_ZHIHU_CLI'):
        return cli(['search','zhihu','--query',query,'--count','4'])
    return request('/api/v1/content/zhihu_search?'+urllib.parse.urlencode({'Query':query,'Count':4}))

def complete(prompt):
    if os.getenv('DUKOU_ZHIHU_CLI'):
        result=cli(['answer','--model','zhida-fast-1p5','--query',prompt])
    else:
        result=request('/v1/chat/completions',{'model':'zhida-fast-1p5','stream':False,'messages':[{'role':'user','content':prompt}]})
    return result['choices'][0]['message']['content'].strip()
