from pathlib import Path
import importlib.util
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
ROUTER = ROOT / 'scripts' / 'next_action.py'
RULES = ROOT / 'references' / 'routing-rules.json'
ASSETS = ROOT / 'assets'

spec = importlib.util.spec_from_file_location('next_action', ROUTER)
if spec is None or spec.loader is None:
    raise SystemExit('cannot load router')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

EXPECT = {
    'routing-fixture-idor.json': ('PROCEED_WITH_TOP_RANKED_HYPOTHESES', {'idor'}),
    'routing-fixture-ssrf-prereq.json': ('WAIT_FOR_PREREQUISITES', {'ssrf'}),
    'routing-fixture-missing-scope.json': ('NEEDS_SCOPE_OR_AUTHORIZATION', set()),
    'routing-fixture-spa-shadow.json': ('PROCEED_WITH_TOP_RANKED_HYPOTHESES', {'js-api', 'shadow-api'}),
    'routing-fixture-session-oauth.json': ('PROCEED_WITH_TOP_RANKED_HYPOTHESES', {'session-lifecycle', 'oauth-oidc'}),
    'routing-fixture-grpc-lfi.json': ('PROCEED_WITH_TOP_RANKED_HYPOTHESES', {'grpc', 'path-traversal'}),
    'routing-fixture-protocol-prereq.json': ('WAIT_FOR_PREREQUISITES', {'http-smuggling', 'cache-poison'}),
    'routing-fixture-frameworks.json': ('PROCEED_WITH_TOP_RANKED_HYPOTHESES', {'nextjs', 'springboot', 'laravel'}),
    'routing-fixture-chain-ceiling.json': ('PROCEED_WITH_TOP_RANKED_HYPOTHESES', {'chain-review'}),
    'routing-fixture-command-proto.json': ('PROCEED_WITH_TOP_RANKED_HYPOTHESES', {'command-injection', 'prototype-pollution'}),
    'routing-fixture-recovery-mfa-rate.json': ('PROCEED_WITH_TOP_RANKED_HYPOTHESES', {'password-recovery', 'mfa-flow', 'rate-limit'}),
    'routing-fixture-client-policy.json': ('PROCEED_WITH_TOP_RANKED_HYPOTHESES', {'clickjacking', 'csp'}),
    'routing-fixture-cloud-cicd-prereq.json': ('WAIT_FOR_PREREQUISITES', {'cloud-misconfig', 'cicd'}),
    'routing-fixture-aspnet-injection.json': ('PROCEED_WITH_TOP_RANKED_HYPOTHESES', {'ldap-injection', 'crlf-injection', 'http-parameter-pollution'}),
    'routing-fixture-aspnet.json': ('PROCEED_WITH_TOP_RANKED_HYPOTHESES', {'aspnet'}),
    'routing-fixture-llm-rag.json': ('PROCEED_WITH_TOP_RANKED_HYPOTHESES', {'llm-ai', 'rag-vector'}),
    'routing-fixture-chain-guard.json': ('PROCEED_WITH_TOP_RANKED_HYPOTHESES', {'chain-review'}),
    'routing-fixture-cors-csrf.json': ('PROCEED_WITH_TOP_RANKED_HYPOTHESES', {'cors', 'csrf'}),
    'routing-fixture-parsers-prereq.json': ('WAIT_FOR_PREREQUISITES', {'deserialization', 'ssti', 'xxe'}),
    'routing-fixture-business-infra.json': ('PROCEED_WITH_TOP_RANKED_HYPOTHESES', {'webhook-signature', 'payment-workflow'}),
    'routing-fixture-rce-prereq.json': ('WAIT_FOR_PREREQUISITES', {'rce-chain'}),
    'routing-fixture-client-crypto-xs.json': ('PROCEED_WITH_TOP_RANKED_HYPOTHESES', {'web-crypto', 'xs-leaks'}),
    'routing-fixture-supply-chain-cloud-prereq.json': ('WAIT_FOR_PREREQUISITES', {'dependency-confusion', 'iac-secret-exposure', 'serverless-exposure'}),
    'routing-fixture-business-data-ready.json': ('PROCEED_WITH_TOP_RANKED_HYPOTHESES', {'paywall-entitlement', 'database-exposure', 'api-key-exposure'}),
    'routing-fixture-protocol-abuse-prereq.json': ('WAIT_FOR_PREREQUISITES', {'http2-limits', 'api-abuse'}),
    'routing-fixture-request-signature.json': ('PROCEED_WITH_TOP_RANKED_HYPOTHESES', {'request-signature'}),
    'routing-fixture-mass-assignment.json': ('PROCEED_WITH_TOP_RANKED_HYPOTHESES', {'mass-assignment'}),
    'routing-fixture-upload-execution-prereq.json': ('WAIT_FOR_PREREQUISITES', {'upload-execution-boundary'}),
}

rules = module.load_json(RULES)


def synthetic_ready_state(rule: dict) -> dict:
    """Build a single-rule, offline state that meets only its declared contract."""
    any_signals = rule.get('any', [])
    observations = list(rule.get('all', []))
    if any_signals:
        observations.append(any_signals[0])
    return {
        'case_id': f"synthetic-{rule['id']}",
        'phase': rule['phase'][0],
        'authorization': {'declared': True, 'scope_locked': True},
        'observations': observations,
        'capabilities': list(rule.get('requires', [])),
        'attempted_hypotheses': [],
    }


def check_rule_contracts() -> list[dict]:
    """Prove each individual route can become READY and is suppressible when disproven."""
    failures: list[dict] = []
    for rule in rules['rules']:
        route_id = rule['id']
        isolated = {'rules': [rule]}
        ready = module.route(synthetic_ready_state(rule), isolated)
        ready_ids = {str(item.get('id')) for item in ready['recommended']}
        if ready['decision'] != 'PROCEED_WITH_TOP_RANKED_HYPOTHESES' or route_id not in ready_ids:
            failures.append({
                'rule': route_id,
                'case': 'ready',
                'decision': ready['decision'],
                'recommended': sorted(ready_ids),
            })

        suppressed_state = synthetic_ready_state(rule)
        suppressed_state['attempted_hypotheses'] = [{'id': route_id, 'result': 'DISPROVEN'}]
        suppressed = module.route(suppressed_state, isolated)
        suppressed_ids = {str(item.get('id')) for item in suppressed['suppressed']}
        if route_id not in suppressed_ids:
            failures.append({
                'rule': route_id,
                'case': 'disproven-suppression',
                'decision': suppressed['decision'],
                'suppressed': sorted(suppressed_ids),
            })
    return failures


failures = check_rule_contracts()
for filename, (decision, expected_ids) in EXPECT.items():
    report = module.route(module.load_json(ASSETS / filename), rules)
    ids = {str(x.get('id')) for x in report['recommended']} | {str(x.get('id')) for x in report['prerequisites']}
    if report['decision'] != decision or not expected_ids.issubset(ids):
        failures.append({'fixture': filename, 'decision': report['decision'], 'ids': sorted(ids), 'expected_decision': decision, 'expected_ids': sorted(expected_ids)})
    else:
        print(f'PASS {filename}: {report["decision"]}; {", ".join(sorted(expected_ids)) or "global guard"}')
if failures:
    print(json.dumps(failures, ensure_ascii=False, indent=2), file=sys.stderr)
    raise SystemExit(1)
print(f'PASS: {len(rules["rules"])} isolated rule contracts (READY + DISPROVEN suppression).')
print(f'All {len(EXPECT)} router fixtures passed.')
