"""Task-parametric Panda entry. Reuses R04 guards, Workspace and live body."""
import argparse
import json
from hashlib import sha256
import subprocess
import sys
from pathlib import Path
import time
import urllib.request

from r03f_open import trial, pins, config
from r03re_probe import Continuous
from rua_r05.workspace import Session


def arguments(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--id', required=True)
    p.add_argument('--concise-contract',action='store_true')
    p.add_argument('--workspace-offer', action='store_true')
    p.add_argument('--program-mode', action='store_true')
    p.add_argument('--past-action',action='store_true',help='Isolated: quote an already delivered public action comment beside its own historical receipt')
    p.add_argument('--measured-pads',action='store_true',help='Panda: read-only pad envelope vs earlier queried regions')
    p.add_argument('--ora-ramp',action='store_true',help='Use ORA rate and lead control for the isolated Panda jaw')
    p.add_argument('--pad-depth',action='store_true',help='Panda camera depth in the forecast closing strip')
    p.add_argument('--osc-sweep',action='store_true',help='Isolated empty-hand OSC estimate in preview receipts')
    p.add_argument('--full-lower',action='store_true',
                   help='Isolated R08-F paced support descent using native full OSC inertia')
    p.add_argument('--notebook-display',action='store_true',
                   help='R08SF: show the final binding and retain completed child observations')
    p.add_argument('--window-notebook',action='store_true',
                   help='R08SF: stable archive index, capture identity and ORA opening pose feedback')
    p.add_argument('--carry-notebook',action='store_true',
                   help='Isolated R08SF notebook persistence, staged level transport and archive delivery')
    p.add_argument('--cell-runtime', choices=('sealed','live'),
                   help='Opt-in R08SF single-workspace method catalogue and component owner')
    p.add_argument('--cell-value', action='store_true',help='Isolated streaming comparison: return final Python expression as fallback')
    p.add_argument('--stream-workspace', action='store_true')
    p.add_argument('--reuse-spans', action='store_true', help='Reuse exact tokenizer segments within one Foundation preflight only')
    p.add_argument('--project-opinion', action='store_true')
    p.add_argument('--scene', required=True)
    p.add_argument('--task-file', type=Path, required=True)
    p.add_argument('--followup-task-file', type=Path, action='append', default=[], help='Further user goals after each terminal answer')
    p.add_argument('--duplex', action='store_true', help='Opt-in delegated in-motion visual review')
    p.add_argument('--sensor-stream', action='store_true', help='Opt-in post-control RGB-D publication')
    p.add_argument('--memory-file', type=Path, help='Optional isolated cross-task experience journal')
    p.add_argument('--compare-rolls', action='store_true', help='Read-only fixed-position tool-axis orientation comparison')
    p.add_argument('--pose-axes', action='store_true', help='Show world axes on requested previews')
    p.add_argument('--directed-empty', action='store_true', help='Isolated sensor worker: preserve empty-hand translation direction')
    p.add_argument('--dispatch-scope', action='store_true', help='Separate refused archive reads from the original isolated execution')
    p.add_argument('--prior-depth', action='store_true', help='Compare preview with preceding observed geometry separately')
    p.add_argument('--rejected-geometry', action='store_true', help='Report visible geometry on unstarted implicit-orientation support requests')
    p.add_argument('--plan-images', action='store_true', help='Optional source-bound sampled hand projection tool')
    p.add_argument('--plan-catalogue', action='store_true', help='Optional read of existing Agent-created preview summaries')
    p.add_argument('--world-delta', action='store_true', help='Explicit world-axis TCP displacement notation')
    p.add_argument('--asset-sources', action='store_true', help='Attach original program boundaries to saved workspace reads')
    p.add_argument('--goal-header', action='store_true', help='Retain ongoing user goal at header instead of repeating as newest message')
    p.add_argument('--motion-sheet', action='store_true', help='Show adjacent historical TCP measurements on paged context')
    p.add_argument('--point-sheet', action='store_true', help='Retain same-capture measurements when history is paged')
    p.add_argument('--task-boundaries', action='store_true', help='Keep current-goal historical execution boundaries when context is paged')
    p.add_argument('--release-scope',action='store_true',help='Describe existing release continuity semantics')
    p.add_argument('--pad-relations',action='store_true')
    p.add_argument("--visible-region",action="store_true")
    p.add_argument("--window-pair",action="store_true",help="Also retain the first prepared exposure if distinct and complete")
    p.add_argument("--history-gallery",action="store_true")
    p.add_argument("--history-read-join",action="store_true",help="Compose historical and text reads in the same serial response")
    p.add_argument("--history-provenance",action="store_true",help="Audit coalesced gallery sources without changing the model input")
    p.add_argument('--describe-continuation',action='store_true')
    p.add_argument('--report-spans',action='store_true')
    p.add_argument('--describe-descent',action='store_true')
    p.add_argument('--palm-sources',action='store_true')
    p.add_argument('--plan-relations',action='store_true')
    p.add_argument('--retain-grid',action='store_true')
    p.add_argument('--grid-coverage',action='store_true')
    a = p.parse_args(argv)
    if a.report_spans and not a.plan_relations:p.error('spans require R08 plan relations')
    if a.grid_coverage and not a.retain_grid:
        p.error('grid coverage requires R08 historical projection')
    if a.retain_grid and not (a.id.startswith('R08S') and a.history_gallery and a.history_provenance):
        p.error('R08 projection requires historical gallery with provenance')
    if (a.describe_continuation or a.plan_relations or a.describe_descent or a.palm_sources) and not a.id.startswith('R08S'):
        p.error('R08 isolated options')
    if a.plan_relations and not a.visible_region:
        p.error('plan-relations requires visible-region')
    if a.history_provenance and not a.history_gallery:
        p.error("--history-provenance requires --history-gallery")
    if not a.id.startswith(('R05S','R06S','R07S','R08S')) or not a.id.isalnum():
        p.error('id must be an alphanumeric R05S, R06S, R07S or R08S identity')
    a.sensor_stream = a.sensor_stream or a.duplex
    if a.directed_empty and not a.sensor_stream:
        p.error('--directed-empty requires --sensor-stream or --duplex')
    a.task = a.task_file.read_text().strip()
    a.followups = [p.read_text().strip() for p in a.followup_task_file]
    if any(not t for t in a.followups):
        p.error('follow-up tasks must be nonempty')
    if not a.task:
        p.error('task must be nonempty')
    return a


def run(a, *, plan_read_mixin=None, signal=None, review_mode=None):
    # Validate configuration before reserving a unique attempt. No task labels,
    # evaluation geometry, action sequences or historical trajectories are read.
    if signal is not None:
        from rua_r06.signal import PROFILES
        if (not a.id.startswith(('R06S','R07S','R08S')) or a.scene not in ('R05W','R07W','R08X','R08Y','R08Z') or not a.duplex or not a.directed_empty
                or review_mode not in ('live','serial','early-live','early-serial','early-pull','frame-live','frame-serial','latest-live','latest-serial','latest-after','latest-during') or signal not in PROFILES.values()):
            raise ValueError('R06 dynamic profile')
    join=getattr(a,'history_read_join',False)
    if join and not getattr(a,'history_gallery',False):
        raise ValueError('history-read-join requires history-gallery')
    pair=getattr(a,'window_pair',False)
    draft=getattr(a,'project_opinion',False)
    concise=getattr(a,'concise_contract',False)
    reuse=getattr(a,'reuse_spans',False)
    offer=getattr(a,'workspace_offer',False)
    program_mode=getattr(a,'program_mode',False)
    if program_mode and offer:
        raise ValueError('use one interface presentation per comparison')
    past=getattr(a,'past_action',False)
    if past and not (a.id.startswith('R08SF') and a.goal_header):
        raise ValueError('isolated historical action view needs an explicit task identity')
    pads=getattr(a,'measured_pads',False)
    if pads and not (a.id.startswith('R08SF') and a.visible_region and a.plan_relations):
        raise ValueError('isolated Panda measured geometry uses existing region replies')
    osc_sweep=getattr(a,'osc_sweep',False)
    pad_depth=getattr(a,'pad_depth',False)
    if pad_depth and not osc_sweep:raise ValueError('pad-depth requires open-hand sweep')
    if osc_sweep and not (a.id.startswith('R08SF') and signal and a.directed_empty):
        raise ValueError('requires isolated directed Panda profile')
    echo=getattr(a,'cell_value',False)
    notebook=getattr(a,'cell_runtime',None)
    carry=getattr(a,'carry_notebook',False)
    window=getattr(a,'window_notebook',False)
    display=getattr(a,'notebook_display',False)
    full_lower=getattr(a,'full_lower',False)
    ramp=getattr(a,'ora_ramp',False)
    if ramp and not full_lower:raise ValueError('isolated full_lower comparison required')
    if full_lower and not (display and a.scene=='R08Z' and a.id.startswith('R08SF')):
        raise ValueError('isolated steady displayed notebook required')
    if display and not window:raise ValueError('display requires window notebook')
    if window and not carry:raise ValueError('window notebook requires carry notebook')
    if carry and not (notebook and a.sensor_stream and signal=='steady' and a.directed_empty and
                      a.scene in ('R08Y','R08Z') and a.duplex):
        raise ValueError('isolated steady Panda notebook required')
    if notebook and (not echo or offer or program_mode or review_mode!='latest-live' or draft):
        raise ValueError('single notebook requires isolated streaming and the local sensor path')
    if (offer or program_mode or echo) and not (getattr(a,'stream_workspace',False) and a.id.startswith('R08SF')):
        raise ValueError('Workspace comparison requires Foundation stream')
    if reuse and not a.id.startswith('R08SF'):
        raise ValueError('isolated Foundation only')
    if concise and not (join and a.id.startswith('R08SF')):
        raise ValueError('concise-contract requires Foundation and history-read-join')
    if draft and (not a.id.startswith('R08SF') or review_mode not in ('latest-during','latest-after')):
        raise ValueError('historical reviewer required')
    if pair and (not signal or (review_mode!='latest-live' and not draft)):
        raise ValueError('window-pair requires latest-live')
    cfg = config(a.scene, paced=True)
    pins()
    with urllib.request.urlopen('http://127.0.0.1:11439/v1/models', timeout=5) as r:
        models = json.load(r)['data']
    if not any(m['id'] == 'qwen4' and m['status']['value'] == 'loaded'
               and m['meta']['n_ctx'] == 32768 for m in models):
        raise RuntimeError('service configuration unverified')
    if (Path('r03c_data') / a.id).exists():
        raise ValueError('archived identity')
    with (Path('runs') / ('g-attempt-' + a.id)).open('x') as f:
        json.dump(dict(start=time.time(), scene=a.scene, **(dict(workspace_offer=offer,program_mode=program_mode,**({'cell_runtime':notebook} if notebook else {}),**({'carry_notebook':True} if carry else {}),**({'window_notebook':True} if window else {}),**({'notebook_display':True} if display else {}),**({'full_lower':True} if full_lower else {}),**({'ora_ramp':True} if ramp else {}),**({'measured_pads':True} if pads else {}),**({'osc_sweep':True} if osc_sweep else {}),**({'pad_depth':True} if pad_depth else {}),**({'cell_value':True} if echo else {}),reuse_spans=reuse,concise_contract=concise,project_opinion=draft,stream_workspace=getattr(a,'stream_workspace',False)) if a.id.startswith('R08SF') else {}), **(dict(grid_coverage=getattr(a,'grid_coverage',False),retain_grid=getattr(a,'retain_grid',False),describe_continuation=a.describe_continuation,describe_descent=getattr(a,'describe_descent',False),palm_sources=getattr(a,'palm_sources',False),plan_relations=a.plan_relations,report_spans=getattr(a,'report_spans',False)) if a.id.startswith("R08S") else {}), window_pair=pair, history_read_join=join, history_gallery=getattr(a,"history_gallery",False), history_provenance=getattr(a,"history_provenance",False), visible_region=getattr(a,'visible_region',False), pad_relations=getattr(a,'pad_relations',False),**({'past_action':True} if past else {}),model=models,
                       task=a.task, source='autonomous', stage=a.id[:3],**({'memory_index':True} if getattr(a,'memory_index',False) else {}),motion_monitor=getattr(a,'motion_monitor',False),signal=signal,review_mode=review_mode,
                       code=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),
                       worktree_status=subprocess.check_output(['git','status','--porcelain'],text=True),
                       task_sha256=sha256(a.task.encode()).hexdigest(),
                       followup_sha256=[sha256(t.encode()).hexdigest() for t in a.followups],
                       interpreter=sys.executable,compare_rolls=a.compare_rolls,pose_axes=a.pose_axes,directed_empty=a.directed_empty,dispatch_scope=a.dispatch_scope,prior_depth=a.prior_depth,rejected_geometry=a.rejected_geometry,
                       asset_sources=a.asset_sources,goal_header=a.goal_header,task_boundaries=a.task_boundaries,release_scope=a.release_scope,motion_sheet=a.motion_sheet,world_delta=a.world_delta,plan_images=a.plan_images,plan_catalogue=a.plan_catalogue,point_sheet=a.point_sheet,sensor_stream=a.sensor_stream,duplex=a.duplex,
                       memory_file=None if a.memory_file is None else str(a.memory_file.resolve())), f)
    body=Continuous
    if a.sensor_stream:
        from r03re_window import SENSOR,DIRECTED
        class SensorBody(Continuous):
            worker_flags=(("--r06-"+signal) if signal else DIRECTED if a.directed_empty else SENSOR,)
            if carry:worker_flags+=('--r08f-ora-level',)
            if window:worker_flags+=('--r08f-ora-hold',)
            if full_lower:worker_flags+=('--r08f-full-lower',)
            if ramp:worker_flags+=('--r08f-ora-ramp',)
        body=SensorBody
    b = body(cfg)
    try:
        policy=Session
        if a.sensor_stream:
            from rua_r05.sensors import SensorSession
            policy=SensorSession
        if a.duplex:
            from rua_r05.duplex import DuplexSession
            policy=DuplexSession
        if a.plan_catalogue:
            from rua_r05.plan_catalogue import CatalogueMixin
            policy=type('CatalogueSession',(CatalogueMixin,policy),{})
        if a.plan_images:
            from rua_r05.plan_image_view import PlanImageMixin
            policy=type('PlanImageSession',(plan_read_mixin or PlanImageMixin,policy),{})
        if a.world_delta:
            from rua_r05.world_delta import WorldDeltaMixin
            policy=type('WorldDeltaSession',(WorldDeltaMixin,policy),{})
        if a.rejected_geometry:
            from rua_r05.rejected_geometry import RejectedGeometry
            policy=type('GeometrySession',(RejectedGeometry,policy),{})
        if a.prior_depth:
            from rua_r05.prior_depth import PriorDepth
            policy=type('PriorSession',(PriorDepth,policy),{})
        if a.pose_axes:
            from rua_r05.pose_axes import PoseAxes
            policy=type('PoseSession',(PoseAxes,policy),{})
        if a.compare_rolls:
            from rua_r05.roll_options import RollOptions
            policy=type('RollSession',(RollOptions,policy),{})
        if signal:
            from rua_r06.watch import Watch
            from rua_r06.locked import RetainLock
            from rua_r06.latest import Latest
            observer=Latest if review_mode.startswith('latest-') else Watch
            policy=type('MotionSession',(observer,RetainLock,policy),dict(review_mode=review_mode,window_pair=pair))
        if getattr(a,'pad_relations',False):
            if not a.world_delta:raise ValueError('requires world_delta')
            from rua_r07b.spatial import SpatialRead
            policy=type('SpatialSession',(SpatialRead,policy),{})
        if getattr(a,"visible_region",False):
            if not a.pad_relations: raise ValueError("visible-region needs pad-relations")
            from rua_r07c.region import RegionRead
            policy=type("RegionSession",(RegionRead,policy),{})
        if getattr(a,"history_gallery",False):
            if not a.sensor_stream:raise ValueError("gallery needs sensor stream")
            from rua_r07cm.gallery import HistoryGallery
            policy=type("GallerySession",(HistoryGallery,policy),{})
            if getattr(a,"history_provenance",False):
                from rua_r07cm.provenance import SensorProvenance
                policy=type("GalleryAudit",(SensorProvenance,policy),{})
            if join:
                from rua_r07c.read_join import ReadJoin
                policy=type("JoinedReads",(ReadJoin,policy),{})
        if getattr(a,'describe_continuation',False):
            from rua_r08.option import Option
            policy=type('ExplicitOption',(Option,policy),{})
        if getattr(a,'describe_descent',False):
            from rua_r08.option import DescentWindow
            policy=type('WindowDescription',(DescentWindow,policy),{})
        if getattr(a,'palm_sources',False):
            from rua_r08.palm_hint import PalmHint
            policy=type('PalmSourceDescription',(PalmHint,policy),{})
        if getattr(a,'plan_relations',False):
            from rua_r08.relations import PlanRelations
            policy=type('PlanRelationsSession',(PlanRelations,policy),dict(report_spans=getattr(a,'report_spans',False)))
        if getattr(a,'retain_grid',False):
            from rua_r08.retain import RetainGrid
            policy=type('ActiveGrid',(RetainGrid,policy),{})
        if getattr(a,'grid_coverage',False):
            from rua_r08.coverage import Coverage
            policy=type('GridCoverage',(Coverage,policy),{})
        if draft:
            from rua_r08f.opinion import MotionOpinion
            policy=type('DraftSession',(MotionOpinion,policy),{})
        if concise:
            from rua_r08f.presentation import Presentation
            policy=type('ExplicitSession',(Presentation,policy),{})
        if offer:
            from rua_r08f.presentation import WorkspaceOffer
            policy=type('OfferSession',(WorkspaceOffer,policy),{})
        if program_mode:
            from rua_r08f.presentation import ProgramMode
            policy=type('ProgramSession',(ProgramMode,policy),{})
        if osc_sweep:
            from rua_r08f.approach import OpenMotion
            policy=type('OpenMotionSession',(OpenMotion,policy),dict(pad_depth=pad_depth))
        if pads:
            from rua_r08f.pad_view import MeasuredPads
            policy=type('MeasuredPadsSession',(MeasuredPads,policy),{})
        if past:
            from rua_r08f.past_action import ShowPastAction
            policy=type('PastActionSession',(ShowPastAction,policy),{})
        if carry:
            from rua_r08f.transport import TransferRoute
            policy=type('TransportSession',(TransferRoute,policy),{})
        if notebook:
            from rua_r08f.panda_cell import Notebook
            policy=type('NotebookSession',(Notebook,policy),dict(live_statements=notebook=='live',retain_cells=carry))
        if carry:
            from rua_r08f.archived_reads import ArchiveProgress
            policy=type('ArchiveSession',(ArchiveProgress,policy),{})
        if window:
            from rua_r08f.prefix_layout import StableDirectory
            from r03f_clearance import ClearanceFeedback
            policy=type('WindowSession',(StableDirectory,ClearanceFeedback,policy),
                        dict(stable_directory=True,capture_identity=True,data_inspection=display))
        s = policy(b, 'conditional')
        s.foundation_enabled=a.id.startswith('R08SF')
        s.stream_enabled=s.foundation_enabled and getattr(a,'stream_workspace',False)
        s.echo_value=echo
        s.reuse_spans=reuse
        s.release_scope=a.release_scope
        s.dispatch_scope=a.dispatch_scope
        s.goal_header=a.goal_header
        s.task_boundaries=a.task_boundaries
        s.asset_sources=a.asset_sources
        s.point_sheet=a.point_sheet
        s.motion_sheet=a.motion_sheet
        s.memory_path = a.memory_file
        s.active_task = a.task
        s.active_task_event = s.event('current_user_task',task=a.task,source='actual user task file')
        try:
            if s.current()['remaining_actor_steps'] is not None or s.limit is not None:
                raise RuntimeError('unexpected cumulative budget')
            s.event('r05_config', tag=a.id, compare_rolls=a.compare_rolls,pose_axes=a.pose_axes,directed_empty=a.directed_empty,dispatch_scope=a.dispatch_scope, prior_depth=a.prior_depth, rejected_geometry=a.rejected_geometry, scene=a.scene, task=a.task,
                    source='autonomous', runtime='R04 Tasks/Continuous',
                    decision_cap=None, cumulative_token_cap=None,
                    session_seconds=None, step_cap=None)
            trial(s, a.task, s.deadline, followup_tasks=a.followups)
        finally:
            s.close()
    finally:
        b.close()


if __name__ == '__main__':
    run(arguments())
