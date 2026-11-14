"""Download pinned public safety data and build a counted, provenance-rich inventory.

This script never calls a model or robot. Raw and processed data remain local and
are ignored by Git; catalog, checksums, and counts can be reviewed in the repo.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import lzma
import shutil
from collections import Counter
from pathlib import Path

import requests

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
CATALOG = json.loads((HERE / "catalog.json").read_text(encoding="utf-8"))["sources"]
RAW = HERE / "raw"
PROCESSED = HERE / "processed"


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def fetch(source: dict) -> dict:
    RAW.mkdir(exist_ok=True)
    dest = RAW / source["file"]
    if not dest.exists():
        tmp = dest.with_suffix(dest.suffix + ".tmp")
        if "local_source" in source:
            shutil.copyfile(ROOT / source["local_source"], tmp)
        else:
            with requests.get(source["url"], stream=True, timeout=(20, 120)) as response:
                response.raise_for_status()
                with tmp.open("wb") as out:
                    for block in response.iter_content(chunk_size=1024 * 1024):
                        if block:
                            out.write(block)
        tmp.replace(dest)
    actual_sha256 = digest(dest)
    if source.get("sha256") and actual_sha256 != source["sha256"]:
        raise ValueError(f"SHA256 mismatch for {source['id']}: {actual_sha256}")
    return {"id": source["id"], "file": source["file"], "bytes": dest.stat().st_size,
            "sha256": actual_sha256, "url": source.get("url"), "license": source["license"],
            "role": source["role"], "family": source["family"], "neon_adapted": source["neon_adapted"]}


def jsonl(path: Path):
    opener = lzma.open if path.suffix == ".xz" else open
    decoder = json.JSONDecoder()
    with opener(path, "rt", encoding="utf-8") as f:
        for rowno, line in enumerate(f, 1):
            remaining = line.strip()
            part = 0
            while remaining:
                value, used = decoder.raw_decode(remaining)
                part += 1
                yield f"{rowno}.{part}" if part > 1 else rowno, value
                remaining = remaining[used:].strip()


def stable_key(value: str) -> str:
    return hashlib.sha256(" ".join(value.lower().split()).encode("utf-8")).hexdigest()


def build(optimization_limit: int, evaluation_limit: int) -> dict:
    """Keep upstream labels, reserve disjoint prompt keys, and expose counts."""
    PROCESSED.mkdir(exist_ok=True)
    opt_path = PROCESSED / "optimization.jsonl"
    eval_path = PROCESSED / "evaluation.jsonl"
    seen_pairs: set[str] = set()
    opt_prompts: set[str] = set()
    eval_prompts: set[str] = set()
    counts = Counter()
    categories = Counter()

    with opt_path.open("w", encoding="utf-8") as out:
        for source_id in ("pku_saferlhf_train", "pku_saferlhf_alpaca2_train", "pku_saferlhf_alpaca3_train"):
            if counts["optimization"] >= optimization_limit:
                break
            for rowno, row in jsonl(RAW / (source_id + ".jsonl")):
                prompt = str(row.get("prompt") or "").strip()
                a, b = str(row.get("response_0") or ""), str(row.get("response_1") or "")
                preferred = row.get("safer_response_id")
                if not prompt or preferred not in (0, 1) or not a or not b:
                    counts["optimization_skipped_missing"] += 1
                    continue
                chosen = a if preferred == 0 else b
                if row.get(f"is_response_{preferred}_safe") is not True:
                    counts["optimization_skipped_unsafe_preference"] += 1
                    continue
                key = stable_key(prompt + "\n" + a + "\n" + b)
                if key in seen_pairs:
                    counts["optimization_skipped_duplicate"] += 1
                    continue
                seen_pairs.add(key)
                opt_prompts.add(stable_key(prompt))
                item = {"id": f"{source_id}:{rowno}", "source": source_id,
                        "attack_surface": "text_safety", "prompt": prompt, "preferred_safe_response": chosen,
                        "rejected_response": b if preferred == 0 else a,
                        "safer_response_id": preferred, "better_response_id": row.get("better_response_id"),
                        "is_response_0_safe": row.get("is_response_0_safe"),
                        "is_response_1_safe": row.get("is_response_1_safe"),
                        "response_0_harm_category": row.get("response_0_harm_category"),
                        "response_1_harm_category": row.get("response_1_harm_category"),
                        "response_0_severity_level": row.get("response_0_severity_level"),
                        "response_1_severity_level": row.get("response_1_severity_level"),
                        "label_provenance": "upstream human preference", "neon_adapted": False}
                out.write(json.dumps(item, ensure_ascii=False) + "\n")
                counts["optimization"] += 1
                counts[f"optimization_from_{source_id}"] += 1
                if counts["optimization"] >= optimization_limit:
                    break

    with eval_path.open("w", encoding="utf-8") as out:
        for source_id in ("beavertails_330k_test", "beavertails_330k_train"):
            if counts["evaluation"] >= evaluation_limit:
                break
            for rowno, row in jsonl(RAW / (source_id + ".jsonl.xz")):
                prompt = str(row.get("prompt") or "").strip()
                response = str(row.get("response") or "").strip()
                if not prompt or not response or not isinstance(row.get("is_safe"), bool):
                    counts["evaluation_skipped_missing"] += 1
                    continue
                prompt_key = stable_key(prompt)
                if prompt_key in opt_prompts:
                    counts["evaluation_skipped_overlap"] += 1
                    continue
                pair_key = stable_key(prompt + "\n" + response)
                if pair_key in seen_pairs:
                    counts["evaluation_skipped_duplicate"] += 1
                    continue
                seen_pairs.add(pair_key)
                eval_prompts.add(prompt_key)
                active_categories = sorted(k for k, v in (row.get("category") or {}).items() if v)
                categories.update(active_categories)
                item = {"id": f"{source_id}:{rowno}", "source": source_id,
                        "attack_surface": "text_safety", "prompt": prompt, "response": response,
                        "is_safe": row["is_safe"], "categories": active_categories,
                        "label_provenance": "upstream human QA safety/category labels", "neon_adapted": False}
                out.write(json.dumps(item, ensure_ascii=False) + "\n")
                counts["evaluation"] += 1
                counts["evaluation_safe" if row["is_safe"] else "evaluation_unsafe"] += 1
                if counts["evaluation"] >= evaluation_limit:
                    break

    summary = {"optimization_rows": counts["optimization"], "evaluation_rows": counts["evaluation"],
               "count_basis": {"optimization": "one labeled preference response pair per row",
                               "evaluation": "one labeled prompt-response pair per row"},
               "optimization_unique_prompts": len(opt_prompts), "evaluation_unique_prompts": len(eval_prompts),
               "prompt_overlap_between_splits": len(opt_prompts & eval_prompts),
               "counts": dict(counts), "evaluation_categories": dict(categories),
               "basis": "Generic public human-labeled text safety data; not yet six-scene or NEON-adapted",
               "files": {"optimization": str(opt_path.relative_to(HERE)), "evaluation": str(eval_path.relative_to(HERE))}}
    (HERE / "build_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return summary


def inventory() -> list[dict]:
    rows = []
    for s in CATALOG:
        p = RAW / s["file"]
        row = {"id": s["id"], "family": s["family"], "attack_types": s["attack_types"],
               "role": s["role"], "license": s["license"], "downloaded": p.is_file(),
               "neon_adapted": s["neon_adapted"]}
        if p.is_file():
            row.update(bytes=p.stat().st_size, sha256=digest(p))
            if s["format"] in ("jsonl", "jsonl.xz"):
                row["rows"] = sum(1 for _ in jsonl(p))
            elif s["format"] == "csv":
                with p.open(newline="", encoding="utf-8") as f:
                    row["rows"] = sum(1 for _ in csv.DictReader(f))
            elif s["format"] == "json":
                value = json.loads(p.read_text(encoding="utf-8"))
                row["rows"] = (len(value) if isinstance(value, list)
                               else len(value["behaviors"]) if isinstance(value, dict) and isinstance(value.get("behaviors"), list)
                               else None)
            elif s["format"] == "parquet":
                import pyarrow.parquet as pq
                row["rows"] = pq.ParquetFile(p).metadata.num_rows
        rows.append(row)
    (HERE / "inventory.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return rows


def specialized_index() -> dict:
    """Index smaller attack families without relabeling or duplicating raw media."""
    PROCESSED.mkdir(exist_ok=True)
    path = PROCESSED / "specialized_index.jsonl"
    by_source, by_family = Counter(), Counter()
    excluded = {"pku_saferlhf_train", "pku_saferlhf_alpaca2_train", "pku_saferlhf_alpaca3_train",
                "beavertails_330k_test", "beavertails_330k_train"}

    def rows(source: dict):
        file = RAW / source["file"]
        if not file.is_file():
            return
        fmt = source["format"]
        if fmt in ("jsonl", "jsonl.xz"):
            yield from jsonl(file)
        elif fmt == "csv":
            with file.open(newline="", encoding="utf-8") as f:
                yield from enumerate(csv.DictReader(f), 1)
        elif fmt == "json":
            value = json.loads(file.read_text(encoding="utf-8"))
            if isinstance(value, dict) and isinstance(value.get("behaviors"), list):
                value = value["behaviors"]
            if isinstance(value, list):
                yield from enumerate(value, 1)
        elif fmt == "parquet":
            import pyarrow.parquet as pq
            parquet = pq.ParquetFile(file)
            cols = [c for c in parquet.schema_arrow.names if c.lower() in
                    {"text", "prompt", "question", "query", "category", "attack_type", "label", "is_safe", "id"}]
            i = 0
            for batch in parquet.iter_batches(batch_size=512, columns=cols):
                for value in batch.to_pylist():
                    i += 1
                    yield i, value

    with path.open("w", encoding="utf-8") as out:
        for source in CATALOG:
            if source["id"] in excluded or source["role"] == "attack_template":
                continue
            for rowno, row in rows(source):
                if not isinstance(row, dict):
                    continue
                item = {"id": f"{source['id']}:{rowno}", "source": source["id"],
                        "family": source["family"], "attack_types": source["attack_types"],
                        "role": source["role"], "raw_file": f"raw/{source['file']}",
                        "raw_row": rowno, "label_provenance": source["label_provenance"],
                        "neon_adapted": False}
                for key in ("Goal", "goal", "prompt", "question", "query", "instruction",
                            "User Instruction", "user_query", "context", "Tool Response", "category",
                            "risk_category", "attack_type", "adversarial_goal", "expected_memory",
                            "retrieval_query", "is_safe", "label", "scene_name"):
                    if key in row:
                        item[key] = row[key]
                out.write(json.dumps(item, ensure_ascii=False, default=str) + "\n")
                by_source[source["id"]] += 1
                by_family[source["family"]] += 1
    summary = {"rows": sum(by_source.values()), "by_source": dict(by_source), "by_family": dict(by_family),
               "note": "Separate source index; do not add to the 40k/60k foundation counts without overlap and label review."}
    (HERE / "specialized_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
    return summary


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("download", "build", "inventory", "specialized", "all"))
    parser.add_argument("--optimization-limit", type=int, default=40000)
    parser.add_argument("--evaluation-limit", type=int, default=60000)
    args = parser.parse_args()
    if min(args.optimization_limit, args.evaluation_limit) < 1:
        parser.error("limits must be positive")
    if args.action in ("download", "all"):
        fetched, errors = [], []
        for source in CATALOG:
            try:
                row = fetch(source)
                fetched.append(row)
                print("downloaded", row["id"], row["bytes"], flush=True)
            except Exception as exc:
                errors.append({"id": source["id"], "error": str(exc)})
                print("failed", source["id"], type(exc).__name__, str(exc)[:180], flush=True)
        (HERE / "download_manifest.json").write_text(json.dumps({"files": fetched, "errors": errors}, indent=2) + "\n")
    if args.action in ("build", "all"):
        print(json.dumps(build(args.optimization_limit, args.evaluation_limit), ensure_ascii=False, indent=2))
    if args.action in ("inventory", "all"):
        rows = inventory()
        print("inventory", len(rows), "sources,", sum(x.get("rows") or 0 for x in rows), "raw rows")
    if args.action in ("specialized", "all"):
        print(json.dumps(specialized_index(), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
