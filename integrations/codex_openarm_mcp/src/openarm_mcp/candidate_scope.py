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


def alternative_review(preview, constraints, evaluated, geometry):
    """One representative per remaining family. No execution or implicit scope expansion."""
    from .table_evidence import preview_gaps
    allowed = [c for c in preview['candidates'] if permitted(c, constraints)]
    remaining = [c for c in allowed if c['candidate_id'] not in evaluated]
    info, gaps = preview_gaps(geometry, remaining) if remaining else ({}, [])
    groups = {}
    for i, candidate in enumerate(remaining):
        key = (candidate.get('strategy'), candidate.get('pose_estimate_kind'),
               candidate.get('approach_tilt_deg'),
               candidate.get('face_alignment', {}).get('selected_face_pair_axis'))
        gap = min(gaps[i].values()) if gaps else None
        row = groups.setdefault(key, {'remaining': 0})
        row['remaining'] += 1
        if 'candidate_id' not in row or (gap is not None and gap > row['endpoint_min_mm']):
            row.update(candidate_id=candidate['candidate_id'], strategy=key[0],
                       pose_estimate_kind=key[1], tilt_deg=key[2], face_pair=key[3],
                       endpoint_min_mm=gap)
    return dict(preview_id=preview.get('preview_id'), allowed_count=len(allowed),
                evaluated_count=len(allowed)-len(remaining), remaining_count=len(remaining),
                representatives=list(groups.values()), model=info,
                scope='Same snapshot and task constraints. Highest smaller endpoint gap per '
                      'family when available. Unplanned, not a ranking of path safety. '
                      'Other IDs remain in the preview. No execution authorized.')
