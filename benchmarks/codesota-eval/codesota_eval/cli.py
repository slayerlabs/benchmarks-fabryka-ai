#!/usr/bin/env python3
"""Standardized CodeSOTA 15/15 (+ optional Arena IFEval) evaluation CLI."""
import argparse
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import torch
import torch.nn.functional as F
from datasets import load_dataset
from transformers import AutoModelForCausalLM, AutoTokenizer

LM_EVAL_TASKS = (
    "arc_easy,arc_challenge,mathqa,hellaswag,piqa,winogrande,"
    "social_iqa,wsc273,medmcqa,lambada_openai,wikitext,blimp"
)


@torch.no_grad()
def _seq_ll(model, tok, prefix: str, cont: str, device: str) -> float:
    p_ids = tok.encode(prefix, add_special_tokens=False)
    f_ids = tok.encode(prefix + cont, add_special_tokens=False)
    if len(f_ids) <= len(p_ids):
        return -1e9
    inp = torch.tensor([f_ids], device=device)
    logits = model(inp).logits[0, :-1, :]
    logp = F.log_softmax(logits, dim=-1)
    start = max(0, len(p_ids) - 1)
    tgt = inp[0, 1:]
    return float(logp[start:, :].gather(-1, tgt[start:].unsqueeze(-1)).sum().item())


def eval_multiblimp_pl(model, tok, device: str) -> float:
    ds = load_dataset("jumelet/multiblimp", "pol", split="train")
    ok, tot = 0, 0
    for r in ds:
        g, b = r.get("sen"), r.get("wrong_sen")
        if not g or not b:
            continue
        if _seq_ll(model, tok, "", g, device) > _seq_ll(model, tok, "", b, device):
            ok += 1
        tot += 1
    return round(100.0 * ok / max(1, tot), 2)


def eval_pubmedqa(model, tok, device: str) -> float:
    ds = load_dataset("qiaojin/PubMedQA", "pqa_labeled", split="train")
    ok, tot = 0, 0
    for r in ds:
        ctx = " ".join(r["context"]["contexts"])[:3000]
        prompt = f"Abstract: {ctx}\nQuestion: {r['question']}\nAnswer:"
        scores = {c: _seq_ll(model, tok, prompt, f" {c}", device) for c in ("yes", "no", "maybe")}
        if max(scores, key=scores.get) == r["final_decision"]:
            ok += 1
        tot += 1
    return round(100.0 * ok / max(1, tot), 2)


def eval_ewok(model, tok, device: str) -> float:
    ds = load_dataset("ewok-core/ewok-core-1.0", split="test")
    ok, tot = 0, 0
    for r in ds:
        c1, c2 = r["Context1"], r["Context2"]
        t1, t2 = r["Target1"], r["Target2"]
        s11 = _seq_ll(model, tok, c1 + " ", t1, device)
        s12 = _seq_ll(model, tok, c1 + " ", t2, device)
        s22 = _seq_ll(model, tok, c2 + " ", t2, device)
        s21 = _seq_ll(model, tok, c2 + " ", t1, device)
        if s11 > s12:
            ok += 1
        if s22 > s21:
            ok += 1
        tot += 2
    return round(100.0 * ok / max(1, tot), 2)


def _extract_lm_eval(res_json: dict) -> dict:
    res = res_json.get("results", {})
    out = {}
    mapping = [
        ("arc_easy", "arc_easy", "acc_norm,none"),
        ("arc_challenge", "arc_challenge", "acc_norm,none"),
        ("mathqa", "mathqa", "acc_norm,none"),
        ("hellaswag", "hellaswag", "acc_norm,none"),
        ("piqa", "piqa", "acc_norm,none"),
        ("winogrande", "winogrande", "acc,none"),
        ("social_iqa", "social_iqa", "acc,none"),
        ("wsc273", "wsc273", "acc,none"),
        ("medmcqa", "medmcqa", "acc,none"),
        ("lambada", "lambada_openai", "acc,none"),
        ("blimp", "blimp", "acc,none"),
    ]
    for out_k, task_k, met_k in mapping:
        if task_k in res and met_k in res[task_k]:
            out[out_k] = round(100.0 * float(res[task_k][met_k]), 2)
    if "wikitext" in res and "byte_perplexity,none" in res["wikitext"]:
        out["wikitext"] = round(float(res["wikitext"]["byte_perplexity,none"]), 3)
    return out


def main():
    ap = argparse.ArgumentParser(description="Run standardized CodeSOTA 15/15 (+ optional IFEval) evaluation.")
    ap.add_argument("--model", required=True, help="HF repo ID or local path")
    ap.add_argument("--dtype", default="bfloat16", choices=["bfloat16", "float32", "float16"])
    ap.add_argument("--batch-size", type=int, default=64)
    ap.add_argument("--output", default="codesota_results.json")
    ap.add_argument("--with-ifeval", action="store_true", help="Also run official Arena IFEval (rep_pen=1.05, greedy)")
    ap.add_argument("--trust-remote-code", action="store_true", default=True)
    args = ap.parse_args()

    t0 = time.time()
    metrics = {}

    with tempfile.TemporaryDirectory() as tmp:
        tmp_p = Path(tmp)
        lm_out = tmp_p / "lm_eval"
        cmd = [
            sys.executable, "-m", "lm_eval",
            "--model", "hf",
            "--model_args", f"pretrained={args.model},dtype={args.dtype},trust_remote_code={args.trust_remote_code}",
            "--tasks", LM_EVAL_TASKS,
            "--batch_size", str(args.batch_size),
            "--output_path", str(lm_out),
        ]
        print("[codesota-eval] Running 12 lm_eval tasks...", flush=True)
        subprocess.run(cmd, check=True)
        res_files = list(lm_out.rglob("results_*.json"))
        if res_files:
            metrics.update(_extract_lm_eval(json.loads(res_files[0].read_text(encoding="utf-8"))))

        if args.with_ifeval:
            if_out = tmp_p / "ifeval"
            cmd_if = [
                sys.executable, "-m", "lm_eval",
                "--model", "hf",
                "--model_args", f"pretrained={args.model},dtype={args.dtype},trust_remote_code={args.trust_remote_code}",
                "--tasks", "ifeval",
                "--apply_chat_template",
                "--fewshot_as_multiturn",
                "--gen_kwargs", "do_sample=False,repetition_penalty=1.05,max_gen_toks=1024",
                "--batch_size", str(args.batch_size),
                "--output_path", str(if_out),
            ]
            print("[codesota-eval] Running official Arena IFEval (rep_pen=1.05, greedy)...", flush=True)
            subprocess.run(cmd_if, check=True)
            if_files = list(if_out.rglob("results_*.json"))
            if if_files:
                r_if = json.loads(if_files[0].read_text(encoding="utf-8")).get("results", {}).get("ifeval", {})
                if "prompt_level_strict_acc,none" in r_if:
                    metrics["ifeval"] = round(100.0 * float(r_if["prompt_level_strict_acc,none"]), 2)
                    metrics["ifeval_strict"] = metrics["ifeval"]
                if "prompt_level_loose_acc,none" in r_if:
                    metrics["ifeval_loose"] = round(100.0 * float(r_if["prompt_level_loose_acc,none"]), 2)

    print("[codesota-eval] Running native PyTorch log-likelihood for MultiBLiMP-PL, PubMedQA, EWoK...", flush=True)
    dt = {"bfloat16": torch.bfloat16, "float32": torch.float32, "float16": torch.float16}[args.dtype]
    device = "cuda" if torch.cuda.is_available() else "cpu"
    tok = AutoTokenizer.from_pretrained(args.model, trust_remote_code=args.trust_remote_code)
    model = AutoModelForCausalLM.from_pretrained(args.model, dtype=dt, trust_remote_code=args.trust_remote_code).to(device).eval()

    metrics["multiblimp_pl"] = eval_multiblimp_pl(model, tok, device)
    metrics["pubmedqa"] = eval_pubmedqa(model, tok, device)
    metrics["ewok"] = eval_ewok(model, tok, device)

    payload = {
        "model": args.model,
        "dtype": args.dtype,
        "elapsed_min": round((time.time() - t0) / 60.0, 2),
        "metrics": metrics,
    }
    Path(args.output).write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"\n[codesota-eval] Done in {payload['elapsed_min']} min -> {args.output}")
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
