# S02 [Scientist][HC] Fixed frame and mapping contrast

Frozen 6d96335f. Scientist execution, Monitor pending. Eight local model calls,
no tool execution. One cell per condition. D059 and D064 recorded step20
dual images, matched state and read ID; mapping text alone reversed within
each pair. See protocol manifest and score.py RUNS/D066-073.

|Profile|red original|yellow original|yellow reversed|red reversed|tokens|client seconds|
|---|---|---|---|---|---:|---:|
|None|+|+|+|+|5332|3.577|
|Low|+|−|+|−|5520|5.954|

All eight first decisions chose 30mm X only. None 2/4 directions correct,
neither fixed-mapping image pair nor either fixed-image instruction pair
flipped. Low 4/4 and all four contrasts flipped correctly. Single samples,
fixed order, repeated inputs, variable prefill/cache. Not a test of model
internals, deployment timing, broad reliability, autonomy or task success.
Test actual handoff next. Never treat a uniformly fast answer as a proxy
for useful ongoing decisions.
