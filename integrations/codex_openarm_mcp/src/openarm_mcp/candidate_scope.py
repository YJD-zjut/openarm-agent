"""Task permissions for deterministic search; never infer physical readiness."""
def permitted(candidate, constraints):
    fields = {'face_pairs': lambda c: c.get('face_alignment', {}).get('selected_face_pair_axis'),
              'strategies': lambda c: c.get('strategy'),
              'pose_estimates': lambda c: c.get('pose_estimate_kind', 'raw')}
    tilt=candidate.get('approach_tilt_deg')
    if 'minimum_tilt_deg' in constraints and (tilt is None or tilt<constraints['minimum_tilt_deg']):return False
    if 'maximum_tilt_deg' in constraints and (tilt is None or tilt>constraints['maximum_tilt_deg']):return False
    return all(name not in constraints or value(candidate) in constraints[name]
               for name, value in fields.items())


def select(preview, ids, scope, constraints, checked=()):
    catalog = {c['candidate_id']: c for c in preview['candidates']}
    if any(identity not in catalog for identity in ids):
        raise ValueError('candidate_required')
    selected = [catalog[identity] for identity in ids]
    if any(not permitted(c, constraints) for c in selected):
        raise ValueError('selected_candidate_conflicts_with_task_constraints')
    if scope == 'task':
        selected += [c for c in preview['candidates']
                     if c['candidate_id'] not in ids and permitted(c, constraints)]
    return [c for c in selected if c['candidate_id'] not in checked]
