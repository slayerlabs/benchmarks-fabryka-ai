"""MMLU-PL as Fabryka's Slayer panel defines it (SlayerLab/Slayer1B-1.09 @ b5fb64ff, EVALUATION.json, mmlu_pl):
Eurolingua/mmlux @ 7fb62cf0, 57 `hendrycks_<subject>_PL_test.jsonl` files (14,042 items), prompts of the OpenGPT-X
lm-eval fork @ 0018eb9b (`ogx_mmlux_pl-*.yaml`, downloaded at run time), 0-shot, answer letter " A".." D" scored
by log-likelihood, plain accuracy micro-averaged over all items, float32, one leading BOS on every request
(Bench Team's HFLMJedenBOS), context limit 4096.

Only the letter score ("acc") is reproduced. The panel's "cloze" variant is not documented publicly.

Usage: mmlu_pl.py LABEL MODEL_DIR OUT_DIR [--limit N]
"""
import argparse
import json
import sys
import time
import urllib.request
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "common"))  # research/common

REV = "7fb62cf05c1ce9ea550dbfd2ea6c145204344882"
FORK = "OpenGPTX/lm-evaluation-harness"
FORK_REV = "0018eb9b585263476462f02fa23a708cab0c9d30"
FORK_DIR = "lm_eval/tasks/opengptx/ogx_mmlux"


def fork_yamls() -> dict[str, str]:
    """The fork's 57 Polish subject YAMLs at the pinned commit: file name -> text."""
    url = f"https://api.github.com/repos/{FORK}/git/trees/{FORK_REV}?recursive=1"
    tree = json.load(urllib.request.urlopen(url))["tree"]
    names = sorted(Path(t["path"]).name for t in tree
                   if t["path"].startswith(FORK_DIR + "/ogx_mmlux_pl-") and t["path"].endswith(".yaml"))
    raw = f"https://raw.githubusercontent.com/{FORK}/{FORK_REV}/{FORK_DIR}"
    return {n: urllib.request.urlopen(f"{raw}/{n}").read().decode() for n in names}


def build_tasks(dest: Path) -> list[str]:
    """Copy the fork's per-subject YAMLs, replacing only the data source: the dataset has no loading script or
    configs, so each subject reads its pinned JSONL directly (same records, same prompt)."""
    dest.mkdir(parents=True, exist_ok=True)
    names = []
    for name, text in fork_yamls().items():
        cfg = yaml.safe_load(text)
        subject = cfg["dataset_name"].removesuffix("_PL")
        url = f"hf://datasets/Eurolingua/mmlux@{REV}/hendrycks_{subject}_PL_test.jsonl"
        task = {
            "task": cfg["task"],
            "dataset_path": "json",
            "dataset_kwargs": {"data_files": {"test": url}},
            "test_split": "test",
            "output_type": "multiple_choice",
            "doc_to_text": cfg["doc_to_text"],
            "doc_to_choice": cfg["doc_to_choice"],
            "doc_to_target": "answer",
            "description": cfg["description"],
            "metric_list": [{"metric": "acc", "aggregation": "mean", "higher_is_better": True}],
            "metadata": {"version": 0},
        }
        (dest / name).write_text(yaml.safe_dump(task, allow_unicode=True, sort_keys=False))
        names.append(cfg["task"])
    assert len(names) == 57, len(names)
    return names


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("label")
    p.add_argument("model_dir")
    p.add_argument("out")
    p.add_argument("--limit", type=int)
    a = p.parse_args()

    from jeden_bos import HFLMJedenBOS, zbadaj_bos
    from lm_eval import simple_evaluate
    from lm_eval.tasks import TaskManager

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    names = build_tasks(out / "tasks")
    lm = HFLMJedenBOS(pretrained=a.model_dir, dtype="float32", batch_size=1, device="cuda",
                      trust_remote_code=True, max_length=4096)
    bos = zbadaj_bos(lm)
    t0 = time.time()
    res = simple_evaluate(model=lm, tasks=names, num_fewshot=0, limit=a.limit, log_samples=True,
                          task_manager=TaskManager(include_path=str(out / "tasks")))
    secs = time.time() - t0

    per, correct, n = {}, 0, 0
    with (out / "samples.jsonl").open("w") as fs:
        for t in names:
            ss = res["samples"][t]
            c = sum(int(s["acc"]) for s in ss)
            per[t] = {"n": len(ss), "acc": c / len(ss)}
            correct += c
            n += len(ss)
            for s in ss:
                fs.write(json.dumps({"task": t, "doc_id": s["doc_id"], "id": s["doc"].get("id"),
                                     "target": s["target"], "acc": s["acc"],
                                     "ll": [r[0] for r in s["filtered_resps"]]}) + "\n")
    summary = {
        "label": a.label, "benchmark": "MMLU-PL (Fabryka panel, letter)",
        "dataset": f"Eurolingua/mmlux@{REV}", "prompts": "OpenGPTX/lm-evaluation-harness@0018eb9b ogx_mmlux_pl",
        "n": n, "correct": correct, "acc": correct / n, "se": ((correct / n) * (1 - correct / n) / n) ** 0.5,
        "num_fewshot": 0, "dtype": "float32", "max_length": 4096, "bos": bos, "seconds": round(secs, 1),
        "per_subject": per,
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False))
    print(f"| MMLU-PL | {a.label} | n={n} | acc {100 * correct / n:.2f} ±{100 * summary['se']:.2f} | {secs:.0f} s |")


if __name__ == "__main__":
    main()
