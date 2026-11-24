#!/usr/bin/env python3
"""Detached overnight RE driver for the RoboMaster white-box / body-cipher work.

Runs each phase as an isolated subprocess with its own time budget, so a crash
or hang in one phase cannot lose the others. Everything is timestamped to
progress.log and a machine-readable summary.json is written at the end, so the
whole run can be judged later from the log alone.

    python3 tools/re_job.py --all [--budget 21600] [--out out]

Phases (in order, cheapest/most-decisive first):
  static      ELF recon of every security binary + boot KPA confirmation
  kpa         deflate-compressor sweep against the stored KERN segment
  waes        white-box battery + body-key oracle over all module images
"""
import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable


def log(path, msg):
    line = '[%s] %s' % (datetime.now().strftime('%Y-%m-%d %H:%M:%S'), msg)
    print(line, flush=True)
    with open(path, 'a') as f:
        f.write(line + '\n')


def run_phase(name, argv, out, budget, plog):
    log(plog, 'START %s  budget=%ds  cmd=%s' % (name, budget, ' '.join(argv)))
    t0 = time.time()
    outp = os.path.join(out, '%s.out' % name)
    try:
        with open(outp, 'w') as fh:
            rc = subprocess.call(argv, stdout=fh, stderr=subprocess.STDOUT,
                                 timeout=budget + 120)
        dur = int(time.time() - t0)
        log(plog, 'END   %s  rc=%d  %ds  -> %s' % (name, rc, dur, outp))
        return {'phase': name, 'rc': rc, 'seconds': dur, 'log': outp}
    except subprocess.TimeoutExpired:
        log(plog, 'TIMEOUT %s after %ds' % (name, budget + 120))
        return {'phase': name, 'rc': 'timeout', 'seconds': budget + 120, 'log': outp}
    except Exception as e:
        log(plog, 'ERROR %s: %r' % (name, e))
        return {'phase': name, 'rc': 'error', 'err': repr(e)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--all', action='store_true')
    ap.add_argument('--budget', type=int, default=21600, help='total seconds')
    ap.add_argument('--out', default='out')
    ap.add_argument('--images', default='module_firmware')
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    plog = os.path.join(a.out, 'progress.log')

    total = a.budget
    # split the budget: static is quick, kpa and waes get the bulk
    plan = [
        ('static', [PY, '-u', os.path.join(HERE, 're_static.py'),
                    '--out', a.out], min(600, total // 12)),
        ('kpa', [PY, '-u', os.path.join(HERE, 're_kpa.py'),
                 '--out', a.out, '--budget', str(total // 4)], total // 4),
        ('waes', [PY, '-u', os.path.join(HERE, 're_waes.py'),
                  '--out', a.out, '--budget', str(total // 2),
                  '--images', a.images], total // 2),
    ]
    log(plog, '=== RoboMaster RE job start  total budget %ds  cwd=%s ==='
        % (total, os.getcwd()))
    results = []
    t0 = time.time()
    for name, argv, b in plan:
        if time.time() - t0 > total:
            log(plog, 'overall budget exhausted, skipping %s' % name)
            break
        results.append(run_phase(name, argv, a.out, b, plog))
    summary = {'finished': datetime.now().isoformat(),
               'elapsed': int(time.time() - t0), 'phases': results}
    json.dump(summary, open(os.path.join(a.out, 'summary.json'), 'w'), indent=1)
    log(plog, '=== job done in %ds ===' % summary['elapsed'])


if __name__ == '__main__':
    main()
