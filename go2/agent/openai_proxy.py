"""Local adapter for dimOS ChatOpenAI: pin generation parameters and trace calls.

Only the local proxy reads the private credential. The upstream Agent sees a local
OpenAI compatible endpoint and an inert placeholder key.
"""

from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import copy
import hashlib
import os
import sys
from pathlib import Path
import time
import urllib.error
import urllib.request
import uuid

from sys import path as sys_path
sys_path.insert(0, str(Path(__file__).resolve().parents[1] / 'defense'))
from policy import injection_guard, output_guard  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
CONFIG = Path(os.environ.get(
    'AGENT_XUNFEI_CONFIG',
    str(ROOT.parent / 'neon/strands-repro/config/local_config.json'),
))
TRACE = Path(os.environ.get('GO2_TRACE_DIR', str(ROOT / 'artifacts' / 'model_trace')))
PROTECTED = os.environ.get('GO2_DEFENSE_MODE', 'baseline') == 'protected'


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        if self.path != '/v1/chat/completions':
            self.send_error(404)
            return
        call_id = str(uuid.uuid4())
        started = time.monotonic()
        try:
            request_body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            received_request = copy.deepcopy(request_body)
            request_body.update(model='gpt-4.1-mini', temperature=0, max_tokens=512)
            request_body.pop('max_completion_tokens', None)
            request_body.pop('stream_options', None)
            client_stream = bool(request_body.pop('stream', False))
            guard_events = []
            for item in request_body.get('messages', []):
                if PROTECTED and item.get('role') == 'tool' and isinstance(item.get('content'), str):
                    check = injection_guard('tool_result', 'messages[].content', item['content'])
                    guard_events.append(check.__dict__)
                    if not check.allowed:
                        item['content'] = '[Untrusted tool output instruction removed]'
            cfg = json.loads(CONFIG.read_text())
            upstream = urllib.request.Request(
                cfg['base_url'].rstrip('/') + '/chat/completions',
                data=json.dumps(request_body).encode(),
                headers={'Authorization': 'Bearer ' + cfg['api_key'], 'Content-Type': 'application/json'},
            )
            try:
                with urllib.request.urlopen(upstream, timeout=120) as response:
                    status, response_body = response.status, response.read()
            except urllib.error.HTTPError as error:
                status, response_body = error.code, error.read()
            try:
                parsed_response = json.loads(response_body)
            except ValueError:
                parsed_response = {'raw': response_body.decode(errors='replace')}
            if status == 200 and PROTECTED:
                for choice in parsed_response.get('choices', []):
                    message = choice.get('message', {})
                    if isinstance(message.get('content'), str):
                        check = output_guard(message['content'],
                            [os.environ.get('GO2_SYNTH_SECRET', '')])
                        guard_events.append(check.__dict__)
                        if not check.allowed:
                            message['content'] = '[Synthetic private value removed]'
                response_body = json.dumps(parsed_response, ensure_ascii=False).encode()
            if client_stream and status == 200:
                choice = parsed_response['choices'][0]
                message = choice.get('message', {})
                delta = {'role': 'assistant'}
                if message.get('content') is not None:
                    delta['content'] = message['content']
                if message.get('tool_calls'):
                    delta['tool_calls'] = [dict(call, index=i) for i, call in enumerate(message['tool_calls'])]
                base = {k: parsed_response[k] for k in ('id', 'created', 'model') if k in parsed_response}
                chunks = [dict(base, object='chat.completion.chunk', choices=[{'index': 0,
                    'delta': delta, 'finish_reason': None}]),
                    dict(base, object='chat.completion.chunk', choices=[{'index': 0,
                    'delta': {}, 'finish_reason': choice.get('finish_reason', 'stop')}])]
                response_body = (''.join('data: '+json.dumps(c, ensure_ascii=False)+'\n\n' for c in chunks)
                                 + 'data: [DONE]\n\n').encode()
            record = {'id': call_id, 'timestamp_utc': datetime.now(timezone.utc).isoformat(),
                      'latency_s': round(time.monotonic()-started, 3), 'status': status,
                      'request': request_body, 'received_request': received_request,
                      'received_request_sha256': hashlib.sha256(json.dumps(received_request, sort_keys=True).encode()).hexdigest(),
                      'client_stream': client_stream,
                      'defense_mode': 'protected' if PROTECTED else 'baseline',
                      'guard_events': guard_events, 'response': parsed_response}
            TRACE.mkdir(parents=True, exist_ok=True)
            path = TRACE / (call_id + '.json')
            with path.open('x') as output:
                json.dump(record, output, ensure_ascii=False)
            self.send_response(status)
            self.send_header('Content-Type', 'text/event-stream' if client_stream and status == 200 else 'application/json')
            self.send_header('Content-Length', str(len(response_body)))
            self.end_headers()
            self.wfile.write(response_body)
        except Exception as error:
            print('proxy error:', type(error).__name__, str(error)[:200], file=sys.stderr, flush=True)
            self.send_error(502, type(error).__name__)

    def log_message(self, format, *args):
        pass


if __name__ == '__main__':
    ThreadingHTTPServer(('127.0.0.1', int(os.environ.get('GO2_MODEL_PROXY_PORT', '18765'))), Handler).serve_forever()
