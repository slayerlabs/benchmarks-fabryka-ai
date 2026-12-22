# codesota-eval

Standalone, pip-installable **CodeSOTA 15/15** (+ optional Arena **IFEval**) evaluation package for the [Fabryka AI / SlayerLab Post-Training Arena](https://huggingface.co/spaces/SlayerLab/post-training-arena).

Runs all 15 CodeSOTA tasks in a single command — including native PyTorch log-likelihood scorers for **MultiBLiMP-PL**, **PubMedQA**, and **EWoK** (which break or are missing in `datasets 5.x` / `lm-eval 0.4.13`) — and outputs a JSON directly compatible with `data.json` on the Arena.

## Install

```bash
pip install git+https://github.com/slayerlabs/benchmarks-fabryka-ai.git#subdirectory=benchmarks/codesota-eval
```

## Usage

Run full **CodeSOTA 15/15**:
```bash
codesota-eval --model SlayerLab/Wrobel-1.7B-SFT2 --output results.json
```

Run **CodeSOTA 15/15 + Arena IFEval** (`rep_pen=1.05`, greedy, `max_gen_toks=1024`):
```bash
codesota-eval --model SlayerLab/Wrobel-1.7B-SFT2 --with-ifeval --output results.json
```

## Included Tasks (15/15)

- **lm-eval (0-shot):** `arc_easy`, `arc_challenge`, `mathqa`, `hellaswag`, `piqa`, `winogrande`, `social_iqa`, `wsc273`, `medmcqa`, `lambada_openai`, `wikitext` (byte perplexity ↓), `blimp`
- **Native PyTorch log-likelihood:** `multiblimp_pl` (`jumelet/multiblimp` `pol`), `pubmedqa` (`qiaojin/PubMedQA` `pqa_labeled`), `ewok` (`ewok-core/ewok-core-1.0`)
- **Optional (`--with-ifeval`):** `ifeval` (`google/IFEval`, prompt strict & loose)
