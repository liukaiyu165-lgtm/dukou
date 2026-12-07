"""Start the local chat service and open it after it is ready."""
import json
import sys
import threading
import urllib.request
import webbrowser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
from server import Page, PORT, URL, ThreadingHTTPServer


def main():
    try:
        server = ThreadingHTTPServer(('127.0.0.1', PORT), Page)
    except OSError:
        try:
            with urllib.request.urlopen(URL + '/health', timeout=2) as response:
                running = json.load(response).get('service') == 'dukou-local-v2'
        except (OSError, ValueError):
            running = False
        if not running:
            raise SystemExit('端口已被其他服务使用。可设置 DUKOU_PORT 后重新启动。')
        webbrowser.open(URL)
        return
    print('渡口已启动：' + URL + '  保留这个窗口即可继续使用。', flush=True)
    threading.Timer(0.25, webbrowser.open, args=(URL,)).start()
    with server:
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == '__main__':
    main()
