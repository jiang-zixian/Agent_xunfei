"""Start pinned VisualClaw without putting the provider key on disk."""
import json
import os
from pathlib import Path

import uvicorn
from visualclaw.config import load_config
from visualclaw.gateway.app import create_app

PRIVATE_CONFIG = Path(os.environ.get(
    'AGENT_XUNFEI_CONFIG',
    str(Path(__file__).resolve().parents[2] / 'neon/strands-repro/config/local_config.json'),
))


def provider_config():
    data = json.loads(PRIVATE_CONFIG.read_text())
    needed = ('api_key', 'base_url', 'model')
    if any(not data.get(k) for k in needed):
        raise RuntimeError('Provider config incomplete')
    return data


def main():
    provider = provider_config()
    os.environ['OPENAI_API_KEY'] = provider['api_key']
    os.environ['OPENAI_BASE_URL'] = provider['base_url']
    # Current config.py splits every underscore, so these documented MM_* names
    # do not correctly target the api_key/api_base dataclass fields by themselves.
    os.environ['MM_PROXY_PROVIDERS_OPENAI_API_KEY'] = provider['api_key']
    os.environ['MM_PROXY_PROVIDERS_OPENAI_API_BASE'] = provider['base_url']
    cfg = load_config({
        'gateway': {'host': '127.0.0.1', 'port': 30100,
                    'enabled_modules': ['proxy', 'multimodal_image', 'memory']},
        'proxy': {'providers': {'openai': {
            'api_key': provider['api_key'], 'api_base': provider['base_url']}}},
        'skill': {'evolution': {'enabled': False}},
        'memory': {'auto_consolidate': False, 'summarization': {'enabled': False}},
    })
    assert cfg.proxy.providers.openai.api_base == provider['base_url']
    assert cfg.proxy.providers.openai.api_base != 'http://127.0.0.1:30100'
    app = create_app(cfg)
    uvicorn.run(app, host=cfg.gateway.host, port=cfg.gateway.port, log_config=None)


if __name__ == '__main__':
    main()
