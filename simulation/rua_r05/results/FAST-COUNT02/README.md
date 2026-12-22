# D014 pre-dispatch failure and scoped None count support [Scientist][H]

Scientist diagnosis/implementation/tests. Independent review pending.
Original D014 code65db1365, run4132b2cce408476da81aa9a76288aa7b failed at the
first engine-room count with outside V2 contract. Body initialization occurred;
no model request was sent, no response, no pick/transfer. D015–019 did not start.
Original service and log remain in the original worktree, not relabeled success.

r01_v2_count historically requires Low. New allow_none defaultsFalse and must
be a real boolean. Only the explicit experimental engine-window caller enables
it for None; original Low/A0 contract remains. Template renderer/span/special
Tokens, images, full capacity and provider usage checks remain unchanged. No
fixed +1 adjustment. Real local service template/span counts1228/1229 verified;
this is not proof of generation-side usage or None effectiveness, which new
actual responses must establish. Default unknown profile/implicit opt-in and
non-engine changes stay rejected.127 relevant regressions pass.

D020–025 new IDs follow the same six None cases. D014 failure remains counted;
new source/group does not overwrite it or create a same-time randomized Low
comparison. No model/body/guard/image/goal changes are bundled with the fix.
