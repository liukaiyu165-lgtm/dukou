"""Local MCP stdio tool for searching Zhihu with the official keychain-backed CLI."""
import json
from pathlib import Path
import subprocess
import os
import shutil
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent / 'app'))
from agent_tools import TOOLS, dispatch

CLI = os.environ.get('DUKOU_ZHIHU_CLI') or shutil.which('zhihu-cli')
TOOL = 'search_zhihu_experiences'
SCHEMA = {
    'name': TOOL,
    'description': '在知乎搜索真实回答和文章，返回作者、原帖链接及检索片段。优先从片段判断是否为个人经历。',
    'inputSchema': {
        'type': 'object',
        'properties': {'query': {'type': 'string', 'description': '用户场景对应的中文检索词'}},
        'required': ['query']
    }
}

def search(query):
    if not isinstance(query, str) or not 2 <= len(query.strip()) <= 100:
        raise ValueError('请输入 2 到 100 个字符的检索词')
    if not CLI:
        raise ValueError('请在看山 MCP 配置中填写本机知乎 CLI 的绝对路径 DUKOU_ZHIHU_CLI。')
    result = subprocess.run([CLI, 'search', 'zhihu', '--query', query.strip(), '--count', '5'],
                            capture_output=True, timeout=30)
    if result.returncode:
        raise ValueError('知乎搜索未完成，请检查 CLI 凭据、网络和搜索额度')
    response = json.loads(result.stdout)
    if response.get('Code') != 0:
        raise ValueError('知乎接口返回错误')
    rows = [{key: item.get(key) for key in ('Title', 'AuthorName', 'Url')} |
            {'excerpt': (item.get('ContentText') or '')[:1800]}
            for item in response['Data']['Items']]
    return {'content': [{'type': 'text', 'text': json.dumps(rows, ensure_ascii=False)}]}

def respond(request):
    method = request.get('method')
    params = request.get('params', {})
    if method == 'initialize':
        versions = ['2025-11-25', '2025-06-18', '2025-03-26', '2024-11-05']
        version = params.get('protocolVersion')
        return {'protocolVersion': version if version in versions else versions[0],
                'capabilities': {'tools': {}}, 'serverInfo': {'name': 'dukou-zhihu', 'version': '1.0'}}
    if method == 'ping':
        return {}
    if method == 'tools/list':
        return {'tools': TOOLS if '--web' in sys.argv else [SCHEMA]}
    if method == 'tools/call':
        try:
            name = params.get('name')
            args = params.get('arguments', {})
            if name == TOOL:
                return search(args.get('query'))
            value = dispatch(name, args, search)
            return {'content': [{'type': 'text', 'text': json.dumps(value, ensure_ascii=False)}]}
        except (ValueError, OSError, KeyError, subprocess.TimeoutExpired) as exc:
            message = str(exc) if type(exc) is ValueError else '搜索未完成，请检查工具配置。'
            return {'isError': True, 'content': [{'type': 'text', 'text': message}]}
    raise KeyError(method)

for line in sys.stdin:
    try:
        request = json.loads(line)
        if 'id' not in request:
            continue
        reply = {'jsonrpc': '2.0', 'id': request['id']}
        try:
            reply['result'] = respond(request)
        except KeyError:
            reply['error'] = {'code': -32601, 'message': 'Method not found'}
        print(json.dumps(reply, ensure_ascii=False), flush=True)
    except (TypeError, ValueError, AttributeError):
        continue
