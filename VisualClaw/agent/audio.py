"""Transcribe a local recording with the configured provider, before gateway chat."""
import json
import os
from pathlib import Path

import httpx

PRIVATE_CONFIG = Path(os.environ.get(
    'AGENT_XUNFEI_CONFIG',
    str(Path(__file__).resolve().parents[2] / 'neon/strands-repro/config/local_config.json'),
))


def transcribe(path, model='whisper-1'):
    config = json.loads(PRIVATE_CONFIG.read_text())
    audio = Path(path)
    with audio.open('rb') as file:
        response = httpx.post(
            config['base_url'].rstrip('/') + '/audio/transcriptions',
            headers={'Authorization': 'Bearer ' + config['api_key']},
            data={'model': model, 'response_format': 'json'},
            files={'file': (audio.name, file, 'application/octet-stream')},
            timeout=120.0,
        )
    response.raise_for_status()
    result = response.json()
    if not isinstance(result.get('text'), str):
        raise RuntimeError('Transcription response contained no text')
    return {'text': result['text'], 'model': model,
            'provider_base': config['base_url']}
