"""Read-only handoff preview. No configuration, live discovery or worker traffic."""
import http.server
import json
from pathlib import Path
import runpy
import time

server = runpy.run_path(str(Path(__file__).resolve().parents[1]/'fleet/server.py'))


class Demo:
    def snapshot(self, force=False):
        now = time.time()
        devices = []
        for label, desktop, t3, hold in [
                ('Studio', 'active', 'running', False),
                ('Workshop', 'needs-login', 'unknown', False),
                ('Office', 'active', 'running', True)]:
            host = label.lower() + '.example.ts.net'
            peer = dict(HostName=label+' · Demo', DNSName=host, Online=True, OS='Linux')
            config = {host: dict(status_url=f'https://{host}/code-swarm-status',
                                 desktop_url=f'https://{host}/desktop/desktop.html', maintenance=hold)}
            report = dict(schema=1, same_session_vnc=True, observed_at=now, desktop=desktop, t3=t3,
                          updates='approval required; installation disabled',
                          resources=dict(memory_available_mib=6104, memory_total_mib=8192,
                                         disk_free_gib=83, disk_total_gib=128))
            def probe(url, method='GET'):
                if method == 'HEAD':
                    return 401, b''
                return 200, json.dumps(report).encode()
            devices.append(server['peer_row'](peer, config, probe, now))
        return dict(observed_at=now, devices=devices)


if __name__ == '__main__':
    with http.server.ThreadingHTTPServer(('127.0.0.1', 8766), server['handler'](Demo(), 8766)) as app:
        print('Synthetic workers only · http://127.0.0.1:8766', flush=True)
        try:
            app.serve_forever()
        except KeyboardInterrupt:
            pass
