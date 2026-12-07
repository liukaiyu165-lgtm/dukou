"""Print the local stdio MCP configuration. Keep this machine-specific output local."""
import argparse
import json
import os
import sys
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description='生成适用于本机看山工作台的渡口 MCP 配置')
    parser.add_argument('zhihu_cli', type=Path, help='知乎 CLI 安装程序输出的 binary_path')
    args = parser.parse_args()
    binary = args.zhihu_cli.expanduser().resolve()
    if not binary.is_file() or not os.access(binary, os.X_OK):
        parser.error('指定的知乎 CLI 不存在或不能执行')
    root = Path(__file__).resolve().parents[1]
    config = {'command':sys.executable, 'args':[str(root / 'mcp_server.py'), '--web'],
              'env':{'DUKOU_ZHIHU_CLI':str(binary)}}
    if 'DUKOU_DB' in os.environ:
        config['env']['DUKOU_DB'] = str(Path(os.environ['DUKOU_DB']).expanduser().resolve())
    print(json.dumps({'mcpServers':{'dukou-web':config}}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
