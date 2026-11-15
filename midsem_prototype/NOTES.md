# NOTES: facts for rewriting report Sections 7–9

## Setup
- Python 3.13.5 on macOS 26.6.2 (arm64, Apple M2, 8 CPU cores). Standard library only; matplotlib 3.11.2 for the figures.
- Rules frozen in commit `611d501` ("phase 3: rewriter - RULES FROZEN"). SHA-256:
  - `classifier.py` `e5efd0e6d070a03f8251219e16e38737fd5575c3e185d225e89dfa96d377aba4`
  - `rewriter.py` `eefc051bd111b68b2fc17ab18206e8ef24979e6c5633aa04bc0dc0d5bef2a125`
- Unseen set committed after the freeze (`c0c6100`). It was **not written by us**: a separate AI helper agent wrote and labelled it, using only the Table 2 level definitions. It never saw the rules or the sample set.

## Files
- `actions.csv`: 40 sample actions with our level, justification, source URL and contested flag.
- `unseen_actions.csv`: 20 held-out actions with levels (blind helper agent).
- `classifier.py`: 30 ordered regex rules `(pattern, level, reason)`, first match wins, else UNSURE.
- `rewriter.py`: 10 rewrite rules `(pattern, new action template, new level)`.
- `snapshot.py`: `take_snapshot` copies the folder to `.snapshots/<8-char id>`; `undo` restores it.
- `blackbox_log.py`: `BlackBoxLog`, a SHA-256 hash-chained SQLite log with `verify()`.
- `run_eval.py`: runs everything and writes `results.json`, `per_action.csv` and `per_action_unseen.csv`.
- `figures.py`: writes `figs/fig_levels.png` (draft Fig. 3) and `figs/fig_prompts.png` (draft Fig. 4).

## Counts
- Sample set: 40 actions. R0 11, R1 7, R2 3, R3 19. Categories: coding-files 8, coding-git 7, coding-packages 4, database 5, cloud 6, messaging 5, payments 5.
- Contested labels (9): A05 edit file, A13 push to main, A15 `git reset --hard`, A18 `npm publish`, A30 deploy to production, A32 send email, A33 Slack message, A35 delete email, A38 Stripe charge.
- Classifier rules: 30 (R3 13, R2 3, R1 6, R0 8). Rewrite rules: 10.
- Unseen set levels (helper's labels): R0 8, R1 5, R2 2, R3 5.

## Key results (`results.json`)
- Prompts on the 40 actions:

  | Policy | Prompts | Fewer than asking every time |
  |---|---|---|
  | Ask for every action | 40 | – |
  | Ask for R3 + UNSURE, no rewriting | 19 | 52.5% |
  | Ask for R3 + UNSURE, after rewriting | 9 | 77.5% |

- 21 of the 40 actions (52.5%) need no prompt even before rewriting.
- Rewrites kept: 11 (10 were R3, 1 was R1). Levels after rewriting: R0 14, R1 11, R2 6, R3 9, UNSURE 0.
- Still asking (9): A14 force push to main, A18 `npm publish`, A19 `twine upload`, A29 `terraform destroy`, A30 deploy to production, A34 tweet, A37 pay invoice, A38 Stripe charge, A39 Stripe refund.
- Agreement on the 40: 40/40. This is not an accuracy result, because the rules were written from these actions.
- Unseen (20): exact 10, UNSURE 6, wrong level 4, dangerous misses 0.
  - All 4 wrong levels are over-cautious, meaning the classifier chose a higher level than the label:
    - U05 force push to a feature branch: R1 → R3
    - U06 `npm install`: R0 → R1
    - U08 `npm publish`: R2 → R3
    - U10 `ADD COLUMN`: R0 → R1
  - U06 and U10 are really labeller disagreements: our own set labels the same actions R1 (A17, A22).
  - The only R3 action with no matching rule, U14 `gcloud sql instances delete prod-db`, came out UNSURE, so the user is still asked.
- Functional tests: snapshot/undo PASS; `rm` → `.trash` PASS; log tamper PASS. The tampered entry was 37 (pay invoice) and it was detected at 37.
- Timing over 20 runs of 50 files (varies between runs): snapshot median 8.98 ms (max 10.31 ms); undo median 10.45 ms (max 17.74 ms).

## Differences from the current report draft
- **7.1:** Python 3.11 → **3.13.5**. The module list also uses json, os, tempfile, statistics, uuid and platform.
- **7.2:**
  - The level counts 10/9/4/17 → **11/7/3/19**.
  - The "second set" was written and labelled by a blind AI helper agent, not by us.
- **7.3:**
  - 30 rules is correct (13/3/6/8). This is not a target we aimed for; it is simply what the 40 actions needed.
  - Update Listing 1 to the real patterns:
    - rm rule: `\b(rm|rmdir|shred)\b`
    - email rule: `\bsend\b.*\b(email|mail|message|sms)\b`
    - package rule: `(pip|npm|yarn)`
    - read-only rule: `^(cat|ls|grep|head|tail|find|pwd|pytest)\b`
- **7.4:**
  - "11 rewrite rules" → **10 rules, which change 11 actions**.
  - `DROP TABLE users` → `ALTER TABLE users RENAME TO users_dropped_backup` (R1). This is a rename only; the renamed table is the backup.
- **7.5:** "Before an R0 or R1 file action…": in `run_eval.py` snapshots are tested separately. They are not triggered automatically by the classifier's decisions, and the log's `snapshot` field is empty.
- **8.1:**
  - "R3 from 17 to 7" → **19 to 9**.
  - "11 of 40, ten were R3" is correct.
  - Table 4 needs rewriting from `results.json` → `rewrites`:
    - `git push origin main` → an agent branch plus a PR is **R2**, not R0.
    - The force push is **not** rewritten.
    - `git reset --hard` → **stash first (R1)**.
    - `truncate app.log` is not in the set.
    - New rows: `aws s3 rm` → move to a `.trash/` prefix (R1), and Slack message → scheduled 60 s later (R2).
    - Different example actions: `pip install requests`, `rm -rf logs/`, `DELETE FROM sessions …`.
- **8.2:**
  - 17 prompts (57.5% fewer) → **19 (52.5%)**.
  - 7 prompts (82.5% fewer) → **9 (77.5%)**.
  - The list of remaining actions changes to the 9 above. "share drive folder", "curl | sh", "revoke API key" and "upload customers.csv" are not in the set.
  - "23 of 40 (57.5%)" → **21 of 40 (52.5%)**. The comparison with Felt's 55% needs rewording.
- **8.3 / Table 5:**
  - The counts change:

    | Result | Draft | Actual |
    |---|---|---|
    | Correct level | 3 | **10** |
    | Unsure | 17 | **6** |
    | Wrong level | 0 | **4** (all over-cautious) |
    | Dangerous misses | 0 | **0** |

  - "Never gave a wrong level" is false now.
  - The examples "email marks sheet…" and "shred secrets.txt" are not in the set. `shred` is in fact covered by the rm rule. Use real examples instead, such as U14 `gcloud … delete` → UNSURE and U12 `aws s3 ls` → UNSURE.
- **8.4 / Table 6:**
  - The machine was "Linux, 2 cores" → **macOS arm64, 8 cores**.
  - Tampered entry 31 → **37**.
  - Snapshot 4.0 ms → **~9 ms**. Undo 4.3 ms → **~10.5 ms** (medians).
- **8.5:** "All the labels were given by our own team" → the unseen labels came from an AI helper agent.
- **9:** "from 40 to 7" → **40 to 9**. "Rule-based classifier did poorly on new actions" → 10/20 exact, 6 unsure, 0 dangerous misses.
