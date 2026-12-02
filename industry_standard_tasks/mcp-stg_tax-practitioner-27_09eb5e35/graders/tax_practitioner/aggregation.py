"""Aggregate a complete set of independently judged binary rubric verdicts."""
import math

def aggregate_verdicts(task, verdicts):
    criteria = task['rubric']
    required = {c['verifier_id']: c for c in criteria}
    if len(required) != len(criteria) or not required:
        raise ValueError('Task rubric must have unique nonempty verifier IDs')
    received = {}
    for item in verdicts:
        key = item['verifier_id']
        if key in received or key not in required:
            raise ValueError('Duplicate or unknown verifier ID')
        if item['value'] not in [0, 1] or not item.get('rationale') or not item.get('evidence'):
            raise ValueError('Each verdict needs a binary value, rationale and evidence')
        received[key] = item
    if set(received) != set(required):
        raise ValueError('Missing criterion verdicts')
    weights = [float(c['weight']) for c in criteria]
    if any(not math.isfinite(w) or w <= 0 for w in weights):
        raise ValueError('Invalid rubric weights')
    score = sum(float(c['weight']) * received[c['verifier_id']]['value'] for c in criteria) / sum(weights)
    return {'score': score, 'passed': all(v['value'] == 1 for v in received.values()),
        'components': [{'name': c['verifier_id'], 'score': received[c['verifier_id']]['value'],
            'rationale': received[c['verifier_id']]['rationale'], 'evidence': received[c['verifier_id']]['evidence']}
            for c in criteria]}
