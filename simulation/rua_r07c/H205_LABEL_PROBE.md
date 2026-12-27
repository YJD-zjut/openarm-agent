# H205 · Step-label offline probe

This is a single-turn offline model diagnostic. It did not dispatch robot motion, change physical state, or count as autonomous task success.

## Fixed input

The exact S209 turn-16 history request text and dual-image context were reused. The history image was reconstructed from the immutable S209 native packets for steps 15–65, with opt-in step-number overlays applied after tiling. No frame was removed, selected, recolored, or replaced. The source history task and physical instruction were unchanged.

## Result

Qwen4 returned a move tool call and explicitly identified the red event as **step 60**, then selected positive Y. Usage was 25,229 prompt tokens, 408 completion tokens, 25,637 total tokens. The response must be interpreted as a diagnostic of temporal-index readability, not proof of physical execution or general history understanding.

## Comparison and limits

The original S209 turn-16 context led the model to say “step 50” even though raw packets show the red frame at step 60. H205 with labels correctly named step 60 in this one probe. This is encouraging evidence that visual content was available and step labels reduced an index ambiguity, but it is n=1 and could be sensitive to the changed raster. It does not establish a causal improvement, robust generalization, or safe deployment. A future numbered blind pair should compare original and labelled renderings under identical context and separately verify physical action.
