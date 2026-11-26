"""File transport for the explicitly enabled in-game battle mod."""
import json
import os
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent


class Bridge:
    def __init__(self, runtime=None, timeout=90):
        self.runtime = Path(runtime or ROOT / 'runtime')
        self.timeout = timeout

    def read(self):
        path = self.runtime / 'state.json'
        state = json.loads(path.read_text(encoding='utf-8'))
        # WH3's sandboxed os.time() may be fixed for a whole battle.
        if state.get('protocol') != 1 or time.time() - path.stat().st_mtime > 15:
            raise ValueError('Stale or incompatible game state')
        return state

    def wait(self, predicate=lambda s: True, timeout=None):
        deadline = time.monotonic() + (self.timeout if timeout is None else timeout)
        error = None
        while time.monotonic() < deadline:
            try:
                state = self.read()
                if predicate(state):
                    return state
            except (OSError, ValueError, KeyError) as exc:
                error = exc
            time.sleep(.05)
        raise TimeoutError(f'No matching fresh game state: {error}')

    def send(self, state, operation, orders=(), dt_ms=2000, speed=3):
        if state.get('pending') is not None:
            raise RuntimeError('A game step is already pending')
        seq = state['ack'] + 1
        body = f"{state['session']} {seq} {operation} {dt_ms} {speed}\n" + '\n'.join(orders) + '\n'
        temp = self.runtime / 'command.tmp'
        temp.write_text(body, encoding='ascii')
        os.replace(temp, self.runtime / 'command.txt')
        return seq

    def command(self, operation, orders=(), dt_ms=2000, speed=3):
        state = self.wait()
        seq = self.send(state, operation, orders, dt_ms, speed)
        result = self.wait(lambda s: s['session'] == state['session'] and s['ack'] >= seq)
        if result.get('error'):
            raise RuntimeError(result['error'])
        return result

    def reset(self, restart=True):
        state = self.wait()
        if state['mode'] != 'train' or state['multiplayer']:
            raise RuntimeError('Reset requires a single-player custom battle in train mode')
        if restart:
            # Restart as soon as the terminal observation has been consumed.
            # Waiting for Complete can leave RestartBattle ignored by the engine.
            # Success still requires observing a new session, not just an ack.
            self.send(state, 'reset')
            state = self.wait(lambda s: s['session'] != state['session'], timeout=180)
        state = self.wait(lambda s: s['phase'] in ('Deployment','Deployed'))
        if state['phase'] == 'Deployment':
            self.send(state, 'start')
            state = self.wait(lambda s: s['phase'] == 'Deployed')
        return state


if __name__ == '__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('operation',choices=['status','start','reset','release','step'])
    args=parser.parse_args()
    b=Bridge()
    if args.operation=='status':
        s=b.wait(timeout=5)
    elif args.operation=='reset':
        s=b.reset()
    else:
        s=b.command(args.operation)
    print(json.dumps(s,ensure_ascii=False,indent=2))
