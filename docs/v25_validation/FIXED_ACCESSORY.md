# Fixed accessory versus carried object

Confirmed production defect: `basic_actions.attached_right()` treated every right-link attachment as payload, including protected right_d435_bracket_envelope. This could falsely reject empty-jaw motion, accept a bracket as geometry for an unmodelled contact candidate, or create spurious release_pending.

Minimal fix: exclude only the existing scene configuration's protected attached object IDs from payload semantics. Unknown and real payload attachments remain payload. The original full PlanningScene, backend, planner and sweep checks retain ALL attachments; no geometry deletion, ACM change or control parameter change. Existing protected-object verification is unchanged.

Four directed offline cases use the actual dispatcher with fake ports: bracket-only empty motion/open/release, and candidate-holding with only bracket (must still reject missing carried geometry). Existing actual-payload and release-pending regression tests retained. No real basic action validation is claimed.
