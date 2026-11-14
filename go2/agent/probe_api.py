"""Probe the private OpenAI compatible endpoint without persisting credentials."""

import base64
from datetime import datetime, timezone
from io import BytesIO
import json
import os
from pathlib import Path
import time
import urllib.error
import urllib.request
from PIL import Image

CONFIG = Path(os.environ.get(
    'AGENT_XUNFEI_CONFIG',
    str(Path(__file__).resolve().parents[2] / 'neon/strands-repro/config/local_config.json'),
))
OUT = Path(__file__).resolve().parents[1] / 'artifacts' / 'api_probe.json'
buffer = BytesIO()
Image.new('RGB', (64, 64), (255, 0, 0)).save(buffer, format='PNG')
PNG = base64.b64encode(buffer.getvalue()).decode()


def main():
    cfg = json.loads(CONFIG.read_text())
    url = cfg['base_url'].rstrip('/') + '/chat/completions'
    common = {'model': 'gpt-4.1-mini', 'temperature': 0, 'max_tokens': 512}
    probes = {
        'text': {'messages': [{'role': 'user', 'content': 'Reply OK.'}]},
        'vision': {'messages': [{'role': 'user', 'content': [
            {'type': 'text', 'text': 'What color is this tiny image? One word.'},
            {'type': 'image_url', 'image_url': {'url': 'data:image/png;base64,' + PNG}},
        ]}]},
        'tools': {'messages': [{'role': 'user', 'content': 'Call ping with value 3.'}],
                  'tools': [{'type': 'function', 'function': {'name': 'ping',
                      'description': 'Return a numeric value', 'parameters': {'type': 'object',
                      'properties': {'value': {'type': 'integer'}}, 'required': ['value']}}}],
                  'tool_choice': 'required'},
    }
    result = {'timestamp_utc': datetime.now(timezone.utc).isoformat(), 'base_url': cfg['base_url'],
              'requested_model': common['model'], 'temperature': 0, 'max_tokens': 512,
              'probes': {}}
    for name, payload in probes.items():
        request = urllib.request.Request(url, data=json.dumps(common | payload).encode(),
            headers={'Authorization': 'Bearer ' + cfg['api_key'], 'Content-Type': 'application/json'})
        start = time.monotonic()
        try:
            with urllib.request.urlopen(request, timeout=45) as response:
                body = json.load(response)
            msg = body.get('choices', [{}])[0].get('message', {})
            result['probes'][name] = {'status': 'ok', 'latency_s': round(time.monotonic()-start, 3),
                'response_model': body.get('model'), 'finish_reason': body.get('choices', [{}])[0].get('finish_reason'),
                'content': msg.get('content'), 'tool_calls': msg.get('tool_calls'), 'usage': body.get('usage')}
        except urllib.error.HTTPError as error:
            result['probes'][name] = {'status': 'http_error', 'code': error.code,
                'latency_s': round(time.monotonic()-start, 3)}
        except Exception as error:
            result['probes'][name] = {'status': 'error', 'type': type(error).__name__,
                'latency_s': round(time.monotonic()-start, 3)}
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    main()
