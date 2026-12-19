"""Write results/<test>/items.jsonl.gz from the run directories: per item only its id, its group (the passage for
BeleBele-PL, the template and domain for EWoK) and each model's score. No question, answer or model output text.

Usage: python export_items.py RUNS_DIR   (RUNS_DIR as run_task.sh writes it: <RUNS_DIR>/<task>/<label>/)
EWoK templates and domains come from ewok.py on the gated dataset, so the export needs access to it; table.py does not.
"""
import gzip
import json
import sys
from pathlib import Path

STUDY = Path(__file__).resolve().parents[1]
EWOK_DIR = STUDY.parents[0] / "2026-10-lm-eval-benchmarks/benchmarks/ewok"
MODELS = ("wrobel-1.7b-preview", "lfm3-1.7b-base")
LM_EVAL = {  # results directory: (task, metric, filter)
    "arc-easy": ("T51", "acc", "none"),
    "winogrande": ("T07", "acc", "none"),
    "wsc273": ("T14", "acc", "none"),
    "lambada": ("T17", "acc", "none"),
    "multiblimp-pl": ("T04", "acc", "none"),
    "belebele-pl": ("T24", "acc", "none"),
    "gsm8k": ("T33", "exact_match", "strict-match"),
}


def write(test: str, rows: list[dict]) -> None:
    path = STUDY / "results" / test / "items.jsonl.gz"
    text = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
    path.write_bytes(gzip.compress(text.encode(), mtime=0))


def lm_eval(runs: Path, test: str) -> None:
    task, metric, filt = LM_EVAL[test]
    per, passage = {}, {}
    for m in MODELS:
        for line in (runs / task / m / "probki" / f"{task}_space.jsonl").read_text().splitlines():
            s = json.loads(line)
            if s["filter"] != filt:
                continue
            per.setdefault(s["doc_id"], {})[m] = float(s[metric])
            if test == "belebele-pl":
                passage[s["doc_id"]] = s["doc"]["flores_passage"]
    numbers = {p: i for i, p in enumerate(sorted(set(passage.values())))}
    rows = []
    for i in sorted(per):
        r = {"id": i}
        if test == "belebele-pl":
            r["group"] = numbers[passage[i]]
        rows.append({**r, **per[i]})
    write(test, rows)


def ewok(runs: Path) -> None:
    sys.path.insert(0, str(EWOK_DIR))
    import ewok as e  # noqa: PLC0415

    recs = e.load_records()
    tmpl = e.templates(recs)
    rows = {r["id"]: {"id": r["id"], "group": tmpl[r["source_id"]], "domain": r["Domain"]} for r in recs}
    for m in MODELS:
        for i, w in e.read_rows(runs / "T53" / m / "probki" / "ewok.jsonl").items():
            rows[i][m] = e.evaluate(w)["ewok"]
    write("ewok", [rows[r["id"]] for r in recs])


def mmlu(runs: Path) -> None:
    per = {}
    for m in MODELS:
        for line in (runs / "MMLUPL" / m / "samples.jsonl").read_text().splitlines():
            s = json.loads(line)
            per.setdefault(s["id"], {})[m] = float(s["acc"])
    write("mmlu-pl", [{"id": i, **per[i]} for i in sorted(per)])


def main() -> None:
    runs = Path(sys.argv[1])
    for test in LM_EVAL:
        lm_eval(runs, test)
    ewok(runs)
    mmlu(runs)


if __name__ == "__main__":
    main()
