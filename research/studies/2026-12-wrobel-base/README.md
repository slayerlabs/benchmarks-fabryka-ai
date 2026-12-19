# Wrobel-1.7B-Preview against LFM3-1.7B-Base, one BOS

**Question.** How does the continued pretraining of Wrobel-1.7B-Preview (1B tokens, half Polish) change its parent
LFM3-1.7B-Base, when both are measured by one protocol?

**State:** done, 2026-12-19. No hypotheses were written before the measurement, so this is a measurement only.

## Models

| label | weights | `model.safetensors` SHA-256 |
|---|---|---|
| `wrobel-1.7b-preview` | [`SlayerLab/Wrobel-1.7B-Preview`](https://huggingface.co/SlayerLab/Wrobel-1.7B-Preview) @ `4177e4621878eb893ff796aa1ed006c2aa1455e4` | `6bcfb05ce69c4c2bdae8c3f69df502f9f7ab36a7e2e02c576f9004893b7ec43a` |
| `lfm3-1.7b-base` | [`LiquidAI/LFM3-1.7B-Base`](https://huggingface.co/LiquidAI/LFM3-1.7B-Base) @ `545fc8f4c7b5fa9f405105274cd29c4f8f44b526` (as in the full run) | `61a3f541d65b03a2180d08964bf0d55e349463a2706032814d455ae046bc8b59` |

The Preview repo has an `auto_map` to `configuration_lfm3.py`, `modeling_lfm3.py` and `lfm3_conv.py` but does not ship
them; [`code/prepare_models.sh`](code/prepare_models.sh) adds them from LFM3-1.7B-Base @ `545fc8f` (byte-identical to
the copies in `SlayerLab/Wrobel-1.7B-SFT`).

## Protocol

- **Code:** the central run's [`common/ewaluuj.py`](../../common/ewaluuj.py) (lm-eval 0.4.13, transformers 5.22.1,
  the "new" environment of `tools/przebieg_centralny.sh`), with the arguments of the full run 2026-11: full test set,
  float32, batch 1, no chat template. EWoK: its own `ewok.py`. Command per test:
  [`code/run_task.sh`](code/run_task.sh).
- **BOS:** one leading BOS on every request for both models (`HFLMJedenBOS`, the rule of commit `803d819`). EWoK
  follows its card's rule (no BOS for the LFM3 tokenizer), as in the full run.
- **Shots:** 0-shot; BeleBele-PL (T24) and GSM8K (T33) 5-shot, as `common/zadania.py` defines them.
- **MMLU-PL:** the Slayer panel's letter variant ([`code/mmlu_pl.py`](code/mmlu_pl.py)): `Eurolingua/mmlux`
  @ `7fb62cf0`, 57 Polish subjects, 14042 items, prompts of the OpenGPT-X lm-eval fork @ `0018eb9b`
  (`ogx_mmlux_pl`, downloaded at run time), 0-shot, answer letter by log-likelihood, float32, one BOS. The panel's cloze
  variant is not public and was not run.
- **Deviations:** AMD RX 7900 XTX with torch 2.14.1+rocm7.2 instead of the lock's CUDA torch 2.8.0; other pins as in
  the "new" environment ([`code/setup_env.sh`](code/setup_env.sh) builds it from `common/requirements.lock.txt`).

## Checks

- Wrobel-1.7B-Preview card (same harness, one BOS): ARC-Easy 78.6 and MultiBLiMP-PL 94.41 reproduced; LFM3-1.7B-Base
  column of the card: ARC-Easy 77.86 and MultiBLiMP-PL 89.15 reproduced.
- EWoK on LFM3-1.7B-Base: 65.96, equal to the full run.
- MMLU-PL on `speakleash/Bielik-1.5B-v3` @ `4b250496`: 45.50, the panel reports 45.5.

## Results

Accuracy in %, ± one standard error (the 95% bootstrap interval's half-width / 1.96, as in the full run; MMLU-PL and
EWoK: binomial). The last column is the full run 2026-11, which measured LFM3 without BOS.

| test | Wrobel-1.7B-Preview | LFM3-1.7B-Base | LFM3-1.7B-Base, full run (no BOS) |
|---|---:|---:|---:|
| ARC-Easy (acc) | 78.58 ± 0.84 | 77.86 ± 0.84 | 71.72 |
| WinoGrande (acc) | 61.17 ± 1.27 | 61.48 ± 1.30 | 58.56 |
| WSC273 (acc) | 74.36 ± 2.28 | 72.16 ± 2.38 | 71.43 |
| LAMBADA (acc) | 48.90 ± 0.69 | 51.56 ± 0.69 | 50.69 |
| MultiBLiMP-PL (accuracy) | 94.41 ± 0.40 | 89.15 ± 0.55 | 89.15 |
| BeleBele-PL, 5-shot (acc) | 61.34 ± 1.67 | 69.50 ± 1.58 | not run |
| GSM8K, 5-shot (exact match, strict) | 57.09 ± 1.39 | 64.90 ± 1.30 | not run |
| EWoK | 68.45 ± 0.46 | 65.96 ± 0.46 | 65.96 |
| MMLU-PL, letter (acc) | 42.00 ± 0.42 | 49.88 ± 0.42 | not run |

Result files: `results/<test>/<label>/results_rozszerzone.json`, MMLU-PL in
`results/mmlu-pl/<label>/summary.json` (with the Bielik calibration). Per-item samples are not committed.
