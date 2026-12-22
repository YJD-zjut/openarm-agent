"""Offline completeness evidence. A cleanup end is not task or process success."""


def inspect(events):
    if not events or events[-1]['kind']!='end':
        return dict(closed=False,task_success=None)
    intents={};results={}
    for i,e in enumerate(events):
        if e['kind']=='g2_intent':
            cid=e['cid']
            if cid in intents:raise ValueError('duplicate native intent')
            intents[cid]=(i,e)
        if e['kind']=='g2_result':
            cid=e['cid']
            if cid in results or cid not in intents:raise ValueError('unpaired native result')
            results[cid]=(i,e)
    pending=[dict(call_id=k,tool=e['tool'],event=e['id'],parent=e.get('parent'))
             for k,(_,e) in intents.items() if k not in results]
    boundary=max((i for i,e in enumerate(events) if e['kind'] in ('current_user_task','research_followup')),default=-1)
    answers=[e for i,e in enumerate(events) if e['kind']=='answer' and i>boundary]
    last_intent=max((i for i,_ in intents.values()),default=boundary)
    last_answer=max((i for i,e in enumerate(events) if e['kind']=='answer' and i>boundary),default=-1)
    final_answer=bool(answers) and last_answer>last_intent
    last_result=max((i for i,_ in results.values()),default=boundary)
    after_results=bool(answers) and last_answer>last_result
    return dict(closed=True,pending_native_calls=pending,answer_after_current_task=bool(answers),
                answer_after_last_native_call=final_answer,
                answer_after_last_native_result=after_results,
                interaction_complete=not pending and final_answer and after_results,
                locked=events[-1]['locked'],unknown=events[-1]['unknown'],
                process_exit=None,task_success=None,
                scope='Ledger ordering only, not proof feedback reached the model. Final answer can be wrong, isolation unresolved or process unsuccessful.')
