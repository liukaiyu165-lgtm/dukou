"""Exercise the normal HTTP and stdio entry points with an isolated database."""
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]


def http(base, path, body=None):
    data = json.dumps(body, ensure_ascii=False).encode() if body is not None else None
    request = Request(base + path, data=data, headers={'Content-Type': 'application/json', 'Origin': base})
    with urlopen(request, timeout=5) as response:
        return json.load(response)


class MCP:
    def __init__(self, process):
        self.process = process
        self.sequence = 0

    def request(self, method, params):
        self.sequence += 1
        msg = {'jsonrpc': '2.0', 'id': self.sequence, 'method': method, 'params': params}
        self.process.stdin.write(json.dumps(msg, ensure_ascii=False) + '\n')
        self.process.stdin.flush()
        response = json.loads(self.process.stdout.readline())
        assert response['id'] == self.sequence
        return response['result']

    def call(self, name, args):
        result = self.request('tools/call', {'name': name, 'arguments': args})
        assert not result.get('isError'), f'{name} returned an error'
        return json.loads(result['content'][0]['text'])


def smoke():
    with tempfile.TemporaryDirectory() as temporary:
        with socket.socket() as available:
            available.bind(('127.0.0.1', 0))
            port = available.getsockname()[1]
        base = f'http://127.0.0.1:{port}'
        env = dict(os.environ, DUKOU_PORT=str(port), DUKOU_DB=str(Path(temporary) / 'test.db'),
                   PYTHONDONTWRITEBYTECODE='1', DUKOU_ZHIHU_CLI=str(Path(temporary) / 'missing-cli'))
        with subprocess.Popen([sys.executable, str(ROOT / 'app/server.py')], env=env,
                              stdout=subprocess.DEVNULL) as server:
            try:
                for _ in range(40):
                    if server.poll() is not None:
                        raise RuntimeError('Local server exited before becoming ready')
                    try:
                        if http(base, '/health')['service']=='dukou-local-v2':
                            break
                    except OSError:
                        time.sleep(0.1)
                else:
                    raise RuntimeError('Local server did not become ready')
                with urlopen(base + '/', timeout=5) as page:
                    assert '渡口' in page.read().decode()
                with subprocess.Popen([sys.executable, str(ROOT / 'mcp_server.py'), '--web'], env=env,
                                      stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                      text=True, encoding='utf-8') as process:
                    try:
                        mcp = MCP(process)
                        mcp.request('initialize', {'protocolVersion':'2024-11-05'})
                        installed = {tool['name'] for tool in mcp.request('tools/list', {})['tools']}
                        assert {'dukou_receive','dukou_search','dukou_reply','dukou_law'} <= installed
                        code = http(base, '/api/chat', {})['code']
                        http(base, f'/api/chat/{code}/send', {'nonce':'smoke','page':'home','message':'咖啡行业。'})
                        message = mcp.call('dukou_receive', {'code':code})
                        assert message['purpose'] == 'clarify'
                        reply = {'reply':'想了解行业运作、看看岗位，还是考虑做生意？','status':'clarify','notes':[]}
                        mcp.call('dukou_reply', {'ticket':message['ticket'],'answer':reply,'refs':[]})
                        turns = http(base, f'/api/chat/{code}')['turns']
                        assert len(turns)==1 and json.loads(turns[0]['answer'])==reply
                        http(base, f'/api/chat/{code}/send', {'nonce':'follow','page':'home','message':'先看看这行怎么运转'})
                        message = mcp.call('dukou_receive', {'code':code})
                        assert message['purpose']=='learn'
                        failed = mcp.request('tools/call', {'name':'dukou_search','arguments':{
                            'ticket':message['ticket'],'query':'咖啡行业 产业链 参与者'}})
                        assert failed.get('isError')
                        unavailable = {'reply':'这次未能连接搜索服务。','status':'unavailable','notes':[]}
                        mcp.call('dukou_reply', {'ticket':message['ticket'],'answer':unavailable,'refs':[]})
                        turns = http(base, f'/api/chat/{code}')['turns']
                        assert len(turns)==2 and json.loads(turns[1]['answer'])==unavailable
                    finally:
                        process.stdin.close()
                        process.wait(timeout=5)
            finally:
                server.terminate()
                server.wait(timeout=5)
    print('PASS isolated HTTP ↔ stdio MCP, clarification, context carryover and unavailable search.')


if __name__=='__main__':
    smoke()
