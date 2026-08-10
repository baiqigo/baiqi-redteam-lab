from __future__ import annotations

import argparse
import time


parser = argparse.ArgumentParser()
parser.add_argument("--run-id", required=True)
args = parser.parse_args()

print(f'{{"event":"worker.started","run_id":"{args.run_id}"}}', flush=True)
for stage in ("recon", "attack_surface", "evidence"):
    print(f'{{"event":"worker.progress","stage":"{stage}","run_id":"{args.run_id}"}}', flush=True)
    time.sleep(0.7)
print(f'{{"event":"worker.completed","run_id":"{args.run_id}"}}', flush=True)
