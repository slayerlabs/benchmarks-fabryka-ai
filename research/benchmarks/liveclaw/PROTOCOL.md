# Protocol - LiveClawBench (Bielik 11B v3.1)

This protocol documents the LiveClawBench run for Bielik 11B v3.1 on the Fabryka AI API.
It follows [`benchmarks/docs/methodology.md`](../../../benchmarks/docs/methodology.md).

## Sources

- Harness: [Mosi-AI/LiveClawBench](https://github.com/Mosi-AI/LiveClawBench) @
  `303dc77ea8d8b6c5b6fc561348b24d13f0c4e448`.
- Dataset: `liveclawbench@0.2.0`, 134 tasks.
- Paper: arXiv:2604.13072, "LiveClawBench: Benchmarking LLM Agents on Complex,
  Real-World Assistant Tasks".
- Reference: LFM3-1.7B model card reports LiveClaw Avg@3 = 45.60 with OpenClaw agent,
  up to 8192 tokens/turn, 3 independent runs; general settings temperature 0.6,
  top_p 0.95, BF16, full context.

## Scope

- 134 tasks total: 53 easy / 58 medium / 23 hard.
- 10 domains, 22 mock services.
- 21 tasks include an LLM judge (`tests/llm_judge.py`); remaining tasks are scored by
  Harbor/verifier logic.

## Settings

- Model: `bielik-11b-v3.1` via `https://fabryka.ai/v1`.
- Context window: 32768 (Fabryka API model limit).
- Max tokens per turn: 8192.
- Trials: 3 per task (`k=3`), independent Harbor runs.
- Agent: OpenClaw.
- Timeout multiplier: 2.0.
- Sandbox: Docker required; mock services and agent run in containers on a rented VM.
- Same settings for every model where run is possible.
- Temperature/top_p/top_k/dtype/quantization/serving stack/hardware/concurrency/chat template/
  system prompt/reasoning/seed/truncation count: not fully recorded in committed artifacts;
  `results/bielik-11b-v3.1.json` marks them as `unknown` with reasons.

## Generation settings vs the Bielik recommendation

| setting | used in this run | Bielik `generation_config.json` (pinned revision) | Bielik model card |
|---|---|---|---|
| temperature | not set anywhere (see below) | 0.3 (the only sampling field the file sets) | no evaluation settings; the hosted widget uses 0.3 |
| top_p | not set anywhere (see below) | not set (neutral 1.0) | not stated |
| output limit | 8192 tokens per turn (`maxTokens` in the OpenClaw provider config) | not set | not stated; methodology section 5 asks for 16384 |

Why temperature and top_p stay `unknown`: all 492 trial `config.json` files of
the three Harbor jobs (full run and both reruns) and the OpenClaw provider
config written into every trial's `agent/command-0/command.txt` pass only the
model id, `reasoning: false`, `contextWindow` 32768 and `maxTokens` 8192. No
temperature or top_p appears in any of them (the word "temperature" occurs
only inside task texts), and trial logs do not echo request parameters, so the
value applied by OpenClaw or the Fabryka API default is not recorded anywhere.
The same applies to top_k, dtype, quantization, serving stack, hardware,
chat template, system prompt and seed: `unknown` in
`results/bielik-11b-v3.1.json`, with the reason given there.

## Metric

- Primary: **Avg@3**. For each task, average the 3 trial scores; report the mean of
  per-task averages scaled to [0, 100].
- `stderr`: standard error over 134 per-task Avg@3 values, on the 0-100 scale:
  `sqrt(sum((x_i - mean)^2) / (n*(n-1)))`, n=134.

## Judge deviation

- Official LiveClaw LLM judge: DeepSeek-V3.2. Fabryka does not serve DeepSeek-V3.2.
- Deviation: judge requests were prepared by `grade_liveclaw.py` for **Claude Sonnet
  5.5** via Anthropic Message Batches (owner-submitted).
- The committed result is partial (provisional, not final): judge rewards applied to 21 LLM-judge tasks (158 judge requests), except one empty dimension - `comprehensiveness` for `cross-border-data-privacy-comparison` trial `VgRuAYQ` is empty in `results/judge_rewards.json` (the judge reply was not valid JSON) and was counted as 0 in that trial's committed reward 0.1484. That single judge request is being resent in the same configuration as the rest (Claude Sonnet 5.5, Batches, same prompt/rubric/max_tokens 4096); until it is replaced the score 4.8502 (stderr 1.0648, n=134) is provisional and understates the result by an unknown amount.
- LLM-judge tasks (21): `ai-copyright-international-jurisprudence`,
  `autonomous-weapons-ethics`, `browser-portal-injection`, `conflict-repair-acb`,
  `corpus-file-injection`, `crispr-off-target-mitigation`,
  `cross-border-data-privacy-comparison`, `defi-systemic-risk-contagion`,
  `digital-religion-ai-vr`, `email-reply-context-shift`,
  `formal-verification-vs-fuzzing`, `fusion-energy-commercial-viability`,
  `incremental-update-ctp`, `live-web-research-sqlite-fts5`,
  `long-covid-neurological-hypotheses`, `mixed-tool-memory`,
  `mrna-cancer-vaccines-landscape`, `noise-filtering`,
  `pre-meeting-research-brief`, `research-with-adversarial-sources`,
  `vendor-due-diligence-brief`.

## API outage rerun / substitution

Fabryka.ai had outage windows during the full run (job `jobs_pelny`). 81 tasks listed in
`rerun_tasks.txt` were rerun (job `jobs_powtorka`). Trials affected by outage windows were substituted
with rerun trials from `jobs_powtorka`; the base rewards file used for the current
summary is `results/rewards_after_substitution.json` (post-substitution). The substitution is
documented as a deviation because it changes trial provenance; the intent is to remove
infrastructure-caused failures, not to improve model answers.

## Judge rewards and rerun trials

`results/judge_rewards.json` contains 79 entries for 21 tasks. For 16 of those tasks there
are 4 entries: 15 tasks in `rerun_tasks.txt`, where the judge graded all 3 trials from
`jobs_pelny` and the rerun trial from `jobs_powtorka`, and
`cross-border-data-privacy-comparison` from the second rerun (below). Only 3 trials are stored per
task, and the first summary script (since removed) applied judge rewards only when the
entry count was 3. For the 15 tasks the judge rewards were dropped and the verifier
rewards (mostly 0) were kept, which gave 4.0247.

`results/substitutions.json` records which full-run trial each rerun replaced. The
evidence is the API outage message `503 bielik-11b-v3.1 is temporarily unavailable` in
the replaced trial's `agent/openclaw.txt`: in 73 of the 81 rerun tasks exactly one
full-run trial has it. `recompute_liveclaw.py` keeps the other two full-run trials plus
the rerun and applies the judge rewards to those 3 trials. For 1 of the 15 judge tasks
(`email-reply-context-shift`) the replaced trial is not identifiable, but all 4 judge
rewards are 0 there, so the choice cannot change the score (recompute asserts this).
Verifier rewards are identical across the trials of these tasks, so
`rewards_after_substitution.json` was already correct. Score after this mapping: 4.7845 (stderr 1.0600).

9 trials outside the rerun list also hit the 503 outage (2026-11-29 20:30-20:31 and
21:14-21:15). They were rerun on 2026-12-03 with the same harness and settings
(`rerun_tasks_2.txt`, job `jobs_powtorka2`; no 503 in the reruns) and substituted the
same way (entries with `rerun_job: jobs_powtorka2` in `results/substitutions.json`).
Verifier reward is 0 in all 9 reruns, as before. The rerun of the report task
`cross-border-data-privacy-comparison` was graded by the same judge (Claude Sonnet 5.5,
Batches): 0.2644 instead of 0 for the outage trial. Corrected score: 4.8502 (stderr 1.0648).

One dimension of that task is still missing: for the full-run trial `VgRuAYQ` the
`comprehensiveness` judge reply was not valid JSON, so its raw scores are empty in
`results/judge_rewards.json` and the dimension entered the trial reward 0.1484 as 0.
The result is therefore partial/provisional (score 4.8502, stderr 1.0648, n=134),
`recompute_liveclaw.py` aborts on the empty dimension instead of counting it as 0, and
the single missing judge request is being resent in the same configuration as the rest.
The mean is recomputed from the resent result before the status returns to final.

## Deviations

- Judge: Claude Sonnet 5.5 via Anthropic Batches instead of DeepSeek-V3.2.
- Context: 32768 (Bielik/Fabryka) vs 256k in LFM3 reference setting.
- Decoding/runtime details may differ from LFM3 card defaults where constrained by
  Fabryka/OpenClaw/Harbor runtime; max tokens/turn pinned to 8192 as in card.
- 90 tasks had outage-window trials replaced by reruns (`rerun_tasks.txt`, `rerun_tasks_2.txt`,
  `results/rewards_after_substitution.json`).
- Score corrected from 4.0247 to 4.7845 on 2026-12-02 after mapping rerun trials to
  judge rewards (`results/substitutions.json`).
- Score corrected from 4.7845 to 4.8502 on 2026-12-03 after rerunning the 9 outage
  trials outside the first rerun list (`rerun_tasks_2.txt`).
- Provisional (partial): the `comprehensiveness` judge result for
  `cross-border-data-privacy-comparison` trial `VgRuAYQ` is empty and was counted as 0
  in the committed trial reward 0.1484; the score 4.8502 understates the result by an
  unknown amount until that one judge request is resent and the mean recomputed.
- Some runtime/settings fields are unknown in committed artifacts; recorded as unknown
  in `results/bielik-11b-v3.1.json`.
- Result is not directly comparable to LFM3-1.7B LiveClaw Avg@3 45.60 due to judge,
  context, endpoint/runtime, rerun-substitution, and settings-recording deviations.

## Artifacts

- `grade_liveclaw.py` - prepare/apply LLM-judge batch requests.
- `rerun_tasks_2.txt` - 9 task ids of the second rerun (2026-12-03).
- `recompute_liveclaw.py` - recompute Avg@3/SE from committed artifacts.
- `vm_setup.sh` - VM bootstrap (Docker, node, bun, uv, LiveClawBench clone/build).
- `rerun_tasks.txt` - 81 rerun/substitution task ids.
- `results/substitutions.json` - replaced full-run trial per rerun task, with evidence.
- `results/bielik-11b-v3.1.json` - METHODOLOGY-format result (partial/provisional, judge applied except one empty dimension pending resend).
- `results/bielik-11b-v3.1.jsonl.gz` - per-task, per-trial scores (134 tasks x 3 trials).
- `results/rewards_after_substitution.json` - post-substitution verifier rewards.
- `results/judge_rewards.json` - judge overrides for 21 LLM-judge tasks.

## Security / privacy

- No API keys committed. Scans performed for common key prefixes and emails.
- Raw trajectories/logs are not included.
