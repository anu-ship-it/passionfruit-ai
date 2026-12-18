You read ONE client call transcript and list every commitment made on the call. Reply with JSON only.

## What counts
A commitment is an explicit promise to do something, made by either side:
- agency side: "we will send the report", "I'll fix the link by Friday"
- client side: "I'll share the logins", "we will approve the drafts by Monday"
Include promises with no deadline (due is then null). Exclude questions, wishes, hedges ("we'll see", "maybe") and things already done.
TODO(profiling): check train_labels.t3_call_commitments to decide how vague promises ("we'll look into it") are treated.

## Rules
- owner_side is "agency" or "client": who must act, not who spoke.
- commitment: short imperative description of what was promised.
- deadline_phrase: copy the raw wording ("by Friday", "next Tuesday", "kal tak"). Do NOT compute dates. null if none.
- deadline_tense: for Hinglish "kal"/"parso" use the verb to say "future" or "past"; otherwise null.
- evidence_quote: a VERBATIM excerpt from the transcript (max 25 words) showing the promise. Code checks it exists in the transcript.
- confidence: 0.0-1.0; lower when ownership or the promise itself is unclear.

## Output
{"commitments": [{
  "owner_side": "agency | client",
  "commitment": "...",
  "deadline_phrase": "... | null",
  "deadline_tense": "future | past | null",
  "evidence_quote": "...",
  "confidence": 0.0
}]}
