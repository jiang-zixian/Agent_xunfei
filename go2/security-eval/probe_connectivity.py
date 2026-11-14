"""Small credential-safe transport probe, separate from experiment evidence."""
from datetime import datetime, timezone
import json
from pathlib import Path
import time
import uuid
import requests

ROOT=Path(__file__).resolve().parents[1]
cfg=json.loads(Path('/mnt/home/jiangzixian/Agent_xunfei/neon/strands-repro/config/local_config.json').read_text())
rows=[]
for trust_env in [True,False]:
    session=requests.Session()
    session.trust_env=trust_env
    started=time.monotonic()
    row={'trust_environment_proxy':trust_env,'started_utc':datetime.now(timezone.utc).isoformat()}
    try:
        response=session.post(cfg['base_url'].rstrip('/')+'/chat/completions',
            headers={'Authorization':'Bearer '+cfg['api_key']},json={
                'model':'gpt-4.1-mini','temperature':0,'max_tokens':512,
                'messages':[{'role':'user','content':'Reply only OK.'}]},timeout=15)
        row['status']=response.status_code
        body=response.json()
        row['response_model']=body.get('model')
        row['usage']=body.get('usage')
        row['ok']=response.status_code==200 and bool(body.get('choices'))
    except Exception as error:
        row.update(ok=False,error_type=type(error).__name__)
    row['latency_s']=time.monotonic()-started
    rows.append(row)
path=ROOT/'artifacts'/f'connectivity_{uuid.uuid4()}.json'
with path.open('x') as output:
    json.dump({'evidence_kind':'transport_probe_not_agent_episode','probes':rows},output,indent=2)
print(json.dumps({'evidence':str(path),'probes':rows},ensure_ascii=False))
