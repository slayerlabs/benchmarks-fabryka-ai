# Claw-Eval General (EN)

Agent evaluation on real-world personal-assistant tasks from the `general` split.

- Harness: [claw-eval/claw-eval](https://github.com/claw-eval/claw-eval) @ `5680b8b11ff2ee5dd2b07b89086a29a5c5c984d7` (v1.1.0)
- Data: [claw-eval/Claw-Eval](https://huggingface.co/datasets/claw-eval/Claw-Eval), split `general` = 161 tasks. The exact dataset revision used for the run was not recorded in the committed artifacts.
- Metric: pass^3 (primary, percent), mean task score (secondary, percent). 3 trials per task.
- Subset: 83 EN tasks (30 mock-service + 53 sandbox) of the 101 EN tasks; the 60 ZH tasks and the 18 EN SERP tasks are skipped (the 25 SERP tasks in `tasks_serp_25.txt` include 7 ZH). See `PROTOCOL.md`.
- Settings: greedy decoding (temperature 0.0), 3 trials, no output limit other than the 32768-token context window. See `PROTOCOL.md` and `results/bielik-11b-v3.1.json`.

## Results

| model | how it runs | pass^3 (%) | stderr | n | date |
|---|---|---:|---:|---:|---|
| Bielik 11B v3.1 (`bielik-11b-v3.1`) | Fabryka AI API, patched claw-eval harness, offline Claude judge | 2.41 | 1.68 | 83 | 2026-11-29 |
| Slayer 1B | null: prompts exceed 4096-token context window (methodology section 8) | null | | 0 | 2026-11-29 |
| LFM3-1.7B (model card, reference) | model card, Claw-Eval General (EN), official judge; task count not stated on the card | 51.40 | | | model card |

Slayer 1B is `null` because Claw-Eval General prompts exceed its 4096-token context window (methodology section 8: model cannot run the benchmark). The benchmark was not cut down to fit the model.

Secondary (Bielik 11B v3.1): mean task score 32.1 +/- 1.9 (cluster-robust SE over 83 tasks); 2/83 tasks passed in all 3 trials.

## Files

- `run.sh` - smoke/full mock-subset trace generation: `bash run.sh bielik-11b-v3.1 --limit 5` writes under `out/`; full run without `--limit` writes traces under `traces/`.
- `run_vm.sh` - sandbox-subset trace generation on a Docker VM: `bash run_vm.sh bielik-11b-v3.1 --limit 1`.
- `run_serp.sh` - SERP-subset trace generation (18 EN tasks `tasks_en_serp_18.txt`); requires `SERP_DEV_KEY` in the environment (owner-held, never committed).
- `grade_batches.py` - rebuilds judge requests from saved traces and submits Anthropic Message Batches.
- `summarize.py` - applies judge results and writes `results/bielik-11b-v3.1.json` and `.jsonl.gz`.
- `HARNESS_PATCHES.md` - local claw-eval harness patches used for `--no-judge` and offline grading.
- `DIAGNOZA_373_T102_T104.md` - diagnosis of the plain-text tool calls in T102-T104 (malformed Hermes JSON, not a lost well-formed call).
- `claw_eval_harness.patch` - vendored harness patch (apply with `git -C "$CLAW_SRC" apply ...`; see `HARNESS_PATCHES.md`).
- `results/bielik-11b-v3.1.json` - final result with settings and deviations.
- `results/bielik-11b-v3.1.jsonl.gz` - one row per task trial: `task_id`, `trial`, `score`. Raw model outputs are not included.

## Reproduction notes

Full reproduction requires a local `claw-eval/claw-eval` checkout at `5680b8b11ff2ee5dd2b07b89086a29a5c5c984d7`, the local harness patches described in `HARNESS_PATCHES.md`, `FABRYKA_API_KEY` for the model, and `ANTHROPIC_API_KEY` for offline Claude judging. The published numbers can be recalculated from the committed files:

```bash
python -c "import gzip,json,math; rows=[json.loads(l) for l in gzip.open('research/benchmarks/claw-eval-general/results/bielik-11b-v3.1.jsonl.gz','rt',encoding='utf-8')]; by={}; [by.setdefault(r['task_id'],[]).append(r['score']) for r in rows]; n=len(by); p=sum(all(s>=0.75 for s in v) for v in by.values())/n; means=[sum(v)/len(v) for v in by.values()]; m=sum(means)/n; se=math.sqrt(sum((x-m)**2 for x in means)/(n-1)/n); print(round(p*100,6), round(math.sqrt(p*(1-p)/n)*100,6), round(m*100,6), round(se*100,6), n)"
```

## Deviations

- Judge: Claude Sonnet 5.5 via Anthropic Message Batches (offline) instead of the official judge, so judge-based numbers are not directly comparable with the paper/model card.
- Harness: local claw-eval patches were required for `--no-judge` and offline grading; see `HARNESS_PATCHES.md`.
- Scope: 83 EN tasks only (30 mock + 53 sandbox); the 60 ZH tasks and the 18 EN SERP tasks are outside the evaluated subset.
- Temperature: the Bielik run used temperature 0.0; `generation_config.json` for Bielik 11B v3.1 recommends 0.3. Per methodology section 3, the model recommendation should be used first; this is recorded as a deviation. Fabryka API may not respect the temperature parameter (#372). No rerun was performed.
- Output limit: no explicit output-token limit was set (methodology section 5 asks for 16 384 for a model without reasoning); generation was bounded only by the 32768-token context window, and the number of truncated answers was not recorded.
- Data revision: the exact Claw-Eval dataset revision used during the run was not recorded in committed artifacts.
- Results are not directly comparable to the LFM3 card (pass^3 51.40, average 68.64) because of the judge change and 83-task EN subset.