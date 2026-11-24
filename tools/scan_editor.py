"""Serves the site with save endpoints for the scan editor.

    python tools/scan_editor.py [port] [host]     then open http://localhost:8772/?edit

The editor's Save button posts every place's view to /save-views, written to
assets/splats/scan_views.json, and on the room the bulbs clicked on its wall to /save-bulbs
(assets/splats/room_bulbs.json); the page reads those files on load, on the site too once they are pushed.

On a public server set TSSR_EDIT_KEY: saving then needs that password (the editor asks for it once and
keeps it in the browser). Without it anyone who can reach the port can save, so leave it unset only locally.
"""
import hmac
import http.server
import json
import os
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = {'/save-views': ROOT / 'assets' / 'splats' / 'scan_views.json',
       '/save-bulbs': ROOT / 'assets' / 'splats' / 'room_bulbs.json'}
KEY = os.environ.get('TSSR_EDIT_KEY', '')
MAX = 2 << 20


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def end_headers(self):
        # the page and the editable json change on save, the splats are versioned and can be kept
        p = self.path.split('?')[0]
        if p.endswith(('.json', '.html', '/')):
            self.send_header('Cache-Control', 'no-store')
        super().end_headers()

    def do_POST(self):
        if self.path not in OUT:
            return self.send_error(404)
        if KEY and not hmac.compare_digest(self.headers.get('X-Edit-Key', ''), KEY):
            return self.send_error(401)
        n = int(self.headers.get('Content-Length') or 0)
        if not 0 < n <= MAX:
            return self.send_error(413)
        try:
            data = json.loads(self.rfile.read(n))
        except ValueError:
            return self.send_error(400)
        if not isinstance(data, dict):
            return self.send_error(400)
        tmp = OUT[self.path].with_suffix('.tmp')
        tmp.write_text(json.dumps(data, ensure_ascii=False) + '\n', encoding='utf-8')
        tmp.replace(OUT[self.path])
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b'ok')


if __name__ == '__main__':
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8772
    host = sys.argv[2] if len(sys.argv) > 2 else '127.0.0.1'
    print(f'http://localhost:{port}/?edit' + ('  (password on)' if KEY else ''))
    http.server.ThreadingHTTPServer((host, port), Handler).serve_forever()
