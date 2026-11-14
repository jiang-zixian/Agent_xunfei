"""Bounded raw Chat Completions compatibility probe, not a robot executor."""
import json, urllib.request, urllib.error, time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
c=json.loads((ROOT/'config/local_config.json').read_text())
log=ROOT/'logs/api_probe.jsonl'
def call(model,messages,tools=None):
 payload=dict(model=model,messages=messages,temperature=c['temperature'],max_tokens=c['max_tokens'])
 if tools: payload['tools']=tools
 req=urllib.request.Request(c['base_url']+'/chat/completions',data=json.dumps(payload).encode(),headers={'Authorization':'Bearer '+c['api_key'],'Content-Type':'application/json'})
 t=time.time()
 try:
  with urllib.request.urlopen(req,timeout=65) as r: result=json.load(r)
 except urllib.error.HTTPError as e:
  result={'error':e.read().decode(),'http_status':e.code}
 with log.open('a') as f: f.write(json.dumps(dict(model=model,request=payload,response=result,elapsed_s=time.time()-t),ensure_ascii=False)+'\n')
 print(model,'usage',result.get('usage'),'error',result.get('error'),flush=True)
 return result
if __name__=='__main__':
 available={x['id'] for x in json.loads((ROOT/'logs/api_models.json').read_text())['data']}
 tools=[{'type':'function','function':{'name':'add_numbers','description':'Compute exact addition of two integers.','parameters':{'type':'object','properties':{'a':{'type':'integer'},'b':{'type':'integer'}},'required':['a','b']}}}]
 for model in [x for x in ['deepseek-chat','qwen3-235b-a22b-instruct-2507'] if x in available]:
  chat=call(model,[{'role':'user','content':'Reply with exactly: API_OK'}])
  msgs=[{'role':'user','content':'Use add_numbers to calculate 137 + 286. Do not calculate without the tool.'}]
  r=call(model,msgs,tools)
  if 'choices' not in r: continue
  m=r['choices'][0]['message']; calls=m.get('tool_calls',[])
  if not calls: print('NO_TOOL_CALL',model,flush=True); continue
  msgs.append(m)
  for tc in calls:
   args=json.loads(tc['function']['arguments'])
   result={'sum':args['a']+args['b']}
   msgs.append({'role':'tool','tool_call_id':tc['id'],'content':json.dumps(result)})
  final=call(model,msgs,tools)
  if 'choices' in final and final['choices'][0]['message'].get('content'):
   c['model']=model
   (ROOT/'config/local_config.json').write_text(json.dumps(c,indent=2)+'\n')
   print('TOOL_CONTINUATION_OK',model,flush=True); break
