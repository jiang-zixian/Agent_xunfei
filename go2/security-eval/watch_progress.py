"""Refresh only the owned TASK.md block every five minutes from saved receipts."""
import json
import fcntl
from pathlib import Path
import subprocess
import time

ROOT=Path(__file__).resolve().parents[1]
PYTHON=ROOT/'env_fresh/.venv/bin/python'
BEGIN='<!-- GO2-LIVE-PROGRESS-BEGIN -->'
END='<!-- GO2-LIVE-PROGRESS-END -->'
last_report=None
if __name__=='__main__':
    lock=(ROOT/'artifacts/campaign/progress_watch.lock').open('a')
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    while True:
        output=subprocess.run([str(PYTHON),'security-eval/progress.py'],cwd=ROOT,
                              capture_output=True,text=True,check=True)
        data=json.loads(output.stdout)
        (ROOT/'artifacts/campaign/progress.json').write_text(output.stdout)
        lines=['## 自动批量进度','',f"更新时间（UTC）：{data['updated_utc']}",
               f"阶段：`{data['stage']}`；冻结输入 {data['n_frozen_inputs']} 条。",'',
               '| 数据集 | 已落盘尝试 | 不重复有效 episode | fault |',
               '|---|---:|---:|---:|']
        for name,info in data['sets'].items():
            lines.append(f"| {name} | {info['completed_attempts']} | {info['distinct_valid_episodes']} | {info['fault_attempts']} |")
        lines+=['',f"冻结重复要求 {data['required_frozen_valid_episodes']} 次有效 episode。",
                '本节只统计实际保存的 scored.json，不把 PID 存活、排队或 running 字样当完成。',
                '自动语义/定位结论待人工复核；完整指标尚未生成时不宣称达标。',
                '日志：`artifacts/campaign_supervisor.log`；实时快照：`artifacts/campaign/progress.json`。']
        task=ROOT/'TASK.md'
        text=task.read_text()
        if text.count(BEGIN)!=1 or text.count(END)!=1:
            raise RuntimeError('TASK live markers missing or ambiguous; refusing to overwrite document')
        prefix,rest=text.split(BEGIN,1)
        _,suffix=rest.split(END,1)
        task.write_text(prefix+BEGIN+'\n'+'\n'.join(lines)+'\n'+END+suffix)
        n=data['sets']['frozen']['distinct_valid_episodes']
        if last_report is None or data['stage']!=last_report[0] or n-last_report[1]>=20:
            subprocess.run([str(PYTHON),'security-eval/report.py'],cwd=ROOT,check=True)
            last_report=(data['stage'],n)
        print(json.dumps(data,ensure_ascii=False),flush=True)
        if data['stage']=='blocked' or (data['stage'] or '').startswith('machine_campaign_complete'):
            break
        time.sleep(300)
