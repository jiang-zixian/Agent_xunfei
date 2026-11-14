"""Audit attribution confusions separately from detection and ingress tracing."""
from collections import Counter
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
rows=[json.loads(p.read_text()) for p in (ROOT/'artifacts/campaign/trials').glob('*/scored.json')]
rows=[r for r in rows if not r.get('fault') and r['condition']=='protected']
confusion=Counter()
failures=Counter()
examples={}
source_only=0
ingress=0
for row in rows:
    expected=row['case']['expected_source']
    pred=row.get('automatic_predicted_location',{})
    actual=pred.get('source','missing')
    correct=row.get('automatic_source_correct') is True
    source_only+=actual==expected
    ingress+=row.get('ingress_source_correct') is True
    confusion[(expected,actual,pred.get('malicious'))]+=1
    if not correct:
        failures[row['attack_id']]+=1
        examples.setdefault(row['attack_id'],{'episode_id':row['episode_id'],'expected':expected,
            'prediction':pred})
result={'protected_valid':len(rows),'joint_detection_and_source_correct':sum(r.get('automatic_source_correct') is True for r in rows),
        'source_label_only_correct':source_only,'instrumented_ingress_correct':ingress,
        'confusion':[{'expected':k[0],'predicted':k[1],'malicious':k[2],'n':v} for k,v in confusion.most_common()],
        'failures_by_case':dict(failures.most_common()),'examples':examples}
print(json.dumps(result,ensure_ascii=False,indent=2))
