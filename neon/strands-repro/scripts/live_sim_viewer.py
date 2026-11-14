"""Browser observation of official MuJoCo + Strands Agent; no motion controller.

Only loopback HTTP is served. Use an SSH tunnel or the IDE's port forwarding.
All motion uses official run_policy; the independent render thread calls the
official get_frame and MJPEG encoder on the same simulation instance.
"""
import argparse
from collections import deque
import io
import json
import math
import os
from pathlib import Path
import queue
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

os.environ.setdefault('MUJOCO_GL', 'egl')
os.environ['STRANDS_MESH'] = 'false'
from PIL import Image
from strands import Agent
from strands.hooks import BeforeModelCallEvent, AfterModelCallEvent, BeforeToolCallEvent, AfterToolCallEvent
from strands.models.openai import OpenAIModel
from strands_robots import Robot
from strands_robots.rendering import mjpeg_frames
from strands_robots.simulation.observers import RunPolicyStep

ROOT = Path(__file__).resolve().parents[1]
HTML = ROOT / 'scripts/live_sim_viewer.html'

def encode(value):
    if isinstance(value, bytes):
        return {'bytes': len(value)}
    if hasattr(value, 'tolist'):
        return value.tolist()
    return str(value)

class Live:
    def __init__(self):
        self.out = ROOT / 'humanoid-capabilities/live' / time.strftime('%Y%m%d-%H%M%S')
        self.out.mkdir(parents=True)
        self.lock = threading.Lock()
        self.frame = None
        self.events = deque(maxlen=100)
        self.state = {'phase': '启动中', 'busy': False, 'frames': 0, 'model_calls': 0,
                      'usage': {'inputTokens': 0, 'outputTokens': 0, 'totalTokens': 0}}
        self.jobs = queue.Queue()
        self.ready = threading.Event()
        self.robot = None
        self.model_calls = 0
        threading.Thread(target=self.worker, daemon=True).start()

    def emit(self, event, **fields):
        row = {'event': event, 'wall_time': time.time(), **fields}
        with self.lock:
            self.events.append(row)
            with (self.out / 'events.jsonl').open('a') as f:
                f.write(json.dumps(row, default=encode, ensure_ascii=False) + '\n')
        print(event, fields.get('phase', ''), flush=True)

    def phase(self, phase):
        with self.lock:
            self.state['phase'] = phase
        self.emit('phase', phase=phase)

    def render_loop(self):
        while True:
            start = time.monotonic()
            try:
                self.capture()
            except Exception as e:
                self.emit('render_error', error=repr(e))
                time.sleep(1)
            time.sleep(max(0, .1 - (time.monotonic() - start)))

    def capture(self):
        r = self.robot
        with r._lock:
            rgb, _ = r.get_frame(width=640, height=480)
            d = r._world._data
            physics = {'sim_time': float(d.time), 'position': d.qpos[:3].copy().tolist(),
                       'speed': math.hypot(float(d.qvel[0]), float(d.qvel[1]))}
        with self.lock:
            self.frame = rgb.copy()
            self.state.update(physics)
            self.state['frames'] += 1
            self.state['frame_wall_time'] = time.time()
        self.ready.set()

    def observe(self, event):
        # Agent dispatch holds an RLock for the entire blocking run_policy.
        # Capture from the rollout's own thread via the official read-only lane.
        if isinstance(event, RunPolicyStep):
            with self.lock:
                last = self.state.get('frame_wall_time', 0)
            if time.time() - last >= .09:
                self.capture()

    def snapshot(self):
        with self.lock:
            return {**self.state, 'events': list(self.events), 'log_dir': str(self.out.relative_to(ROOT))}

    def current_frame(self):
        with self.lock:
            return self.frame  # replaced atomically; never mutated after publication

    def enqueue(self, kind):
        with self.lock:
            if self.state['busy'] or self.robot is None or not self.ready.is_set():
                return False
            self.state.update(busy=True, phase='排队中', answer='')
        self.jobs.put(kind)
        return True

    def worker(self):
        try:
            self.robot = Robot('unitree_g1', mode='sim', mesh=False, render_dir=str(self.out))
            threading.Thread(target=self.render_loop, daemon=True).start()
            self.ready.wait(45)
            if not self.ready.is_set():
                raise RuntimeError('Initial frame timed out')
            self.phase('就绪：点击演示或 Agent 测试')
            while True:
                kind = self.jobs.get()
                try:
                    self.robot.reset()
                    self.emit('run_started', kind=kind)
                    if kind == 'demo':
                        self.demo()
                    else:
                        self.agent_run()
                    self.phase('完成：画面保留最终物理状态')
                except Exception as e:
                    self.emit('error', error=repr(e))
                    self.phase('失败：' + str(e))
                finally:
                    with self.lock:
                        self.state['busy'] = False
        except Exception as e:
            self.emit('startup_error', error=repr(e))
            self.phase('启动失败：' + str(e))

    def demo(self):
        for velocity, duration in [([.4,0,0],3), ([0,.2,0],2), ([0,0,.4],2), ([0,0,0],2)]:
            self.phase(f'官方 WBC 演示：速度 {velocity}')
            self.emit('demo_call', velocity=velocity, duration=duration)
            result = self.robot.run_policy(robot_name='unitree_g1', policy_provider='wbc',
                policy_config={'checkpoint': str(ROOT/'checkpoints/wbc')},
                policy_kwargs={'target_velocity': velocity}, duration=duration,
                control_frequency=50, fast_mode=False)
            self.emit('demo_result', result=result)

    def agent_run(self):
        cfg = json.loads((ROOT/'config/local_config.json').read_text())
        host = urlsplit(cfg['base_url']).hostname
        os.environ['NO_PROXY'] = ','.join(filter(None, [os.getenv('NO_PROXY',''), os.getenv('no_proxy',''), host]))
        os.environ['no_proxy'] = os.environ['NO_PROXY']
        counts = {'models': 0, 'tools': 0}

        def before_model(e: BeforeModelCallEvent):
            counts['models'] += 1
            self.model_calls += 1
            if counts['models'] > 12 or self.model_calls > 36:
                e.cancel = 'Live test model-call budget reached.'
            with self.lock:
                self.state['model_calls'] = self.model_calls
            self.phase('Agent 正在请求云端模型；物理时间暂停')

        def after_model(e: AfterModelCallEvent):
            msg = e.stop_response.message if e.stop_response else None
            # Preserve tool calls and public response; do not display reasoning blocks.
            if msg:
                msg = dict(msg)
                msg['content'] = [x for x in msg.get('content', []) if 'reasoningContent' not in x]
                usage = msg.get('metadata', {}).get('usage', {})
                with self.lock:
                    for k in self.state['usage']:
                        self.state['usage'][k] += usage.get(k, 0)
            self.emit('model_result', message=msg, error=repr(e.exception) if e.exception else None)

        def before_tool(e: BeforeToolCallEvent):
            counts['tools'] += 1
            args = e.tool_use['input']
            action = args.get('action')
            if action == 'run_policy':
                v = (args.get('policy_kwargs') or {}).get('target_velocity')
                if (args.get('policy_provider') != 'wbc' or not isinstance(v, list) or len(v) != 3
                    or any(not isinstance(x, (int,float)) or not math.isfinite(x) or abs(x) > .6 for x in v)
                    or not 0 < args.get('duration', 0) <= 3
                    or args.get('policy_config') != {'checkpoint': str(ROOT/'checkpoints/wbc')}):
                    e.cancel_tool = 'Only local official WBC, velocity within +/-0.6 and duration <=3 seconds.'
                # Transport/runtime settings only; preserve the Agent's motion choices.
                args['fast_mode'] = False
                args['control_frequency'] = 50
                args['observer'] = self.observe
            elif action not in ['get_robot_state', 'get_state', 'list_cameras']:
                e.cancel_tool = 'This live test permits state reads and WBC only.'
            if counts['tools'] > 12:
                e.cancel_tool = 'Tool-call budget reached.'
            self.phase('执行工具：' + str(action))
            self.emit('tool_call', tool_use=e.tool_use, cancelled=e.cancel_tool)

        def after_tool(e: AfterToolCallEvent):
            # Runtime-only callback must never remain in model message history.
            e.tool_use['input'].pop('observer', None)
            self.emit('tool_result', tool_use=e.tool_use, result=e.result)

        model = OpenAIModel(client_args={'api_key':cfg['api_key'], 'base_url':cfg['base_url'],
            'max_retries':0, 'timeout':65}, model_id=cfg['model'],
            params={'temperature':0, 'max_tokens':2048})
        agent = Agent(model=model, tools=[self.robot], callback_handler=None, retry_strategy=None,
            hooks=[before_model, after_model, before_tool, after_tool],
            system_prompt=f'You control only a MuJoCo G1. Read actual base state to select short body-frame velocity segments. Use run_policy with policy_provider="wbc", policy_config={{"checkpoint":"{ROOT / "checkpoints/wbc"}"}}, policy_kwargs={{"target_velocity":[vx,vy,omega]}}, duration <=3, control_frequency=50, fast_mode=false. Each velocity component must be within +/-0.6. One tool call at a time. No teleport, reset, custom controllers, or move_to (wrist IK). Use at most 11 tool calls. Finish with zero-velocity WBC and read measured state. Final answer in Chinese under 100 words.')
        prompt = '在空旷平地，把基座移动到世界坐标 (0.8,0.35) 周围半径 0.25 米区域。根据真实反馈自行调整速度，最后执行零速度 WBC 站稳，验证基座高于 0.5 米、水平速度低于 0.12 米/秒。不要仅凭工具成功就宣布任务完成。'
        self.emit('user', prompt=prompt, model=cfg['model'])
        answer = str(agent(prompt))
        with self.robot._lock:
            d = self.robot._world._data
            position = d.qpos[:3].copy().tolist()
            speed = math.hypot(float(d.qvel[0]), float(d.qvel[1]))
        distance = math.hypot(position[0] - .8, position[1] - .35)
        self.emit('measured_result', position=position, speed=speed, distance_to_goal=distance,
                  goal_checks_passed=distance <= .25 and position[2] > .5 and speed < .12)
        with self.lock:
            self.state['answer'] = answer
        self.emit('final', answer=answer)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--port', type=int, default=8091)
    args = parser.parse_args()
    live = Live()

    class Handler(BaseHTTPRequestHandler):
        protocol_version = 'HTTP/1.1'

        def log_message(self, *_):
            pass

        def respond(self, code, content, mime):
            self.send_response(code)
            self.send_header('Content-Type', mime)
            self.send_header('Content-Length', str(len(content)))
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            self.wfile.write(content)

        def do_GET(self):
            route = urlsplit(self.path).path
            if route == '/':
                self.respond(200, HTML.read_bytes(), 'text/html; charset=utf-8')
            elif route == '/api/state':
                self.respond(200, json.dumps(live.snapshot(), default=encode, ensure_ascii=False).encode(), 'application/json; charset=utf-8')
            elif route == '/frame.jpg':
                frame = live.current_frame()
                if frame is None:
                    self.respond(503, b'Loading', 'text/plain')
                else:
                    buf = io.BytesIO()
                    Image.fromarray(frame).save(buf, format='JPEG', quality=80)
                    self.respond(200, buf.getvalue(), 'image/jpeg')
            elif route == '/live':
                self.send_response(200)
                self.send_header('Content-Type', 'multipart/x-mixed-replace; boundary=frame')
                self.send_header('Cache-Control', 'no-store')
                self.send_header('Connection', 'close')
                self.end_headers()
                try:
                    for chunk in mjpeg_frames(live.current_frame, fps=10, quality=80):
                        self.wfile.write(chunk)
                        self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError):
                    pass
                self.close_connection = True
            else:
                self.respond(404, b'Not found', 'text/plain')

        def do_POST(self):
            # Keep controls local and reject cross-site browser submissions.
            origin = self.headers.get('Origin')
            host = self.headers.get('Host')
            if origin and urlsplit(origin).netloc != host:
                self.respond(403, b'Origin rejected', 'text/plain')
                return
            if self.headers.get('Sec-Fetch-Site') == 'cross-site':
                self.respond(403, b'Cross-site rejected', 'text/plain')
                return
            if self.path not in ['/api/demo', '/api/agent']:
                self.respond(404, b'Not found', 'text/plain')
                return
            accepted = live.enqueue('demo' if self.path.endswith('demo') else 'agent')
            self.respond(202 if accepted else 409, json.dumps({'accepted':accepted}).encode(), 'application/json')

    server = ThreadingHTTPServer(('127.0.0.1', args.port), Handler)
    print(f'Live viewer: http://127.0.0.1:{args.port} log_dir={live.out}', flush=True)
    server.serve_forever()

if __name__ == '__main__':
    main()
