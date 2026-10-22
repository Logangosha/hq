---
name: small-change
domain: hq
purpose: Look at a small change to a part before it goes live
type: rule
used_by:
  - rule: small-change             # Principles › Changing parts: a small change waits here, with no tester
decides: human
input: [change, files, checks]     # from change-part's act
choices: { no: don't change it, change: part-manager makes your change and it comes back here, ok: make it live }
comment: { change: required, no: optional }
---
Opens when change-part sends a change that HQ finds small: only wording, a personality, a number or the model changes, nothing about what a part can reach, start or accept. You see only the changed lines and the check results (every change is checked before it gets here). OK writes it; Change has part-manager make your change in the background (the run goes back into Running) and brings it back here once it passes every check; No writes nothing.
