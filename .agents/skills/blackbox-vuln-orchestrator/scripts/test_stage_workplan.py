from pathlib import Path
import importlib.util
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
PLANNER = ROOT / 'scripts' / 'stage_workplan.py'

spec = importlib.util.spec_from_file_location('stage_workplan', PLANNER)
if spec is None or spec.loader is None:
    raise SystemExit('cannot load stage_workplan')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

BASE = {
    'case_id': 'synthetic-stage-plan',
    'authorization': {'declared': True, 'scope_locked': True},
    'observations': [],
    'capabilities': [],
    'attempted_hypotheses': [],
}

CASES = [
    (
        'global-gate',
        {'case_id': 'synthetic-missing-scope', 'phase': 'INTAKE', 'authorization': {}, 'observations': [], 'capabilities': []},
        'NEEDS_SCOPE_OR_AUTHORIZATION',
        {'scope-gate'},
    ),
    ('intake', {**BASE, 'phase': 'INTAKE'}, 'LOCK_SCOPE_AND_CASE', {'scope-and-case'}),
    ('baseline', {**BASE, 'phase': 'SCOPE_LOCKED'}, 'RUN_BASELINE', {'environment-preflight', 'host-baseline'}),
    ('assets', {**BASE, 'phase': 'BASELINE_READY'}, 'MAP_AUTHORIZED_ASSETS', {'passive-asset-candidates', 'bounded-active-confirmation'}),
    ('surface', {**BASE, 'phase': 'ASSET_MAPPED'}, 'MODEL_APPLICATION_SURFACE', {'browser-and-burp-capture', 'javascript-and-api-model'}),
    (
        'specialist-handoff',
        {**BASE, 'phase': 'SURFACE_MODELED', 'observations': ['object_id_parameter', 'multi_tenant_feature'], 'capabilities': ['two_authorized_identities', 'owned_test_object']},
        'ROUTE_EVIDENCE_TO_SPECIALIST',
        {'offline-hypothesis-routing'},
    ),
    ('validation', {**BASE, 'phase': 'VALIDATION_RUNNING'}, 'CAPTURE_EVIDENCE_AND_UPDATE_CASE', {'single-variable-validation', 'case-and-chain-update'}),
    ('terminal', {**BASE, 'phase': 'WAIT_FOR_NEW_SIGNAL'}, 'NO_AUTOMATIC_ACTION', {'terminal-review'}),
]

failures = []
for name, state, decision, expected_steps in CASES:
    report = module.workplan(state)
    actual_steps = {str(item.get('id')) for item in report.get('steps', []) if isinstance(item, dict)}
    if report.get('decision') != decision or not expected_steps.issubset(actual_steps):
        failures.append({'case': name, 'decision': report.get('decision'), 'steps': sorted(actual_steps), 'expected_decision': decision, 'expected_steps': sorted(expected_steps)})
        continue
    raw = json.dumps(report, ensure_ascii=False)
    dangerous = ('http://', 'https://', 'payload', 'webshell', 'curl ', 'Invoke-WebRequest')
    if any(token in raw for token in dangerous):
        failures.append({'case': name, 'reason': 'offline plan unexpectedly contains target/payload transport token'})
        continue
    if name == 'specialist-handoff':
        handoff = report.get('handoff')
        ids = {str(item.get('id')) for item in handoff.get('recommended', [])} if isinstance(handoff, dict) else set()
        if 'idor' not in ids:
            failures.append({'case': name, 'reason': 'expected IDOR specialist handoff', 'ids': sorted(ids)})
            continue
    print(f'PASS {name}: {decision}; {", ".join(sorted(expected_steps))}')

if failures:
    print(json.dumps(failures, ensure_ascii=False, indent=2), file=sys.stderr)
    raise SystemExit(1)
print(f'PASS: {len(CASES)} stage-workplan contracts.')
