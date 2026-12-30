"""Run the real three-arm LLM SQL-agent eval.

Use provider=openrouter with OPENROUTER_API_KEY in the environment, or
provider=opencode with a local OpenCode V2 server and configured model. Keys are
never written to disk or printed. Results go to
examples/startup_capital/out/llm_eval.json and .md.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from onto_ci.llm_eval import render_eval_markdown, run_llm_eval

ROOT = Path(__file__).resolve().parent.parent
BASE = ROOT / "examples" / "startup_capital"
DEFAULT_MODEL = os.environ.get("ONTO_CI_EVAL_MODEL", "nvidia/nemotron-3-ultra-550b-a55b:free")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--provider", choices=["openrouter", "opencode"], default="openrouter")
    parser.add_argument("--model", default=None)
    parser.add_argument("--out-dir", default=str(BASE / "out"))
    parser.add_argument("--cases", default=str(BASE / "questions.jsonl"))
    parser.add_argument("--ontology", default=str(BASE / "startup_capital.ossie.yaml"))
    parser.add_argument("--db", default=str(BASE / "startup_capital.sqlite"))
    parser.add_argument("--notes", default=str(BASE / "data_notes.md"))
    args = parser.parse_args()
    if not args.model:
        args.model = (
            "opencode-go/beam-contributor#max"
            if args.provider == "opencode"
            else DEFAULT_MODEL
        )

    result = run_llm_eval(
        args.ontology,
        args.db,
        args.cases,
        model=args.model,
        notes_path=args.notes,
        on_progress=lambda msg: print(msg, flush=True),
        provider=args.provider,
    )
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "llm_eval.json").write_text(
        json.dumps(result, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    (out_dir / "llm_eval.md").write_text(render_eval_markdown(result), encoding="utf-8")
    for arm, stats in result["arms"].items():
        print(
            f"{arm}: {stats['correct']}/{stats['total']} correct "
            f"(answers {stats['answer_correct']}/{stats['answer_total']}, "
            f"refusals {stats['refusal_correct']}/{stats['refusal_total']})"
        )
    print(f"Wrote {out_dir / 'llm_eval.json'} and {out_dir / 'llm_eval.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
