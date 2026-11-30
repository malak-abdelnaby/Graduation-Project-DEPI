"""Machine-translate the curated question bank into another language with a local model.

Usage (from backend/, with Ollama running on the host):
    python scripts/translate_bank.py --lang ar --model qwen3.5:4b

Writes app/questions/i18n/<lang>.yaml: {questions: {<question id>: <translated text>}}.
Existing entries are kept (so human corrections survive a re-run); only missing ones are
translated. The interview engine uses these texts for non-English interviews; rubrics,
reference answers and keyword checks stay English (ADR-0011).

The output is machine translation and is labelled as such in the file header: review it
before relying on it. Only question texts written by Intervo are sent to the local model.
"""

import argparse
import json
import sys
import urllib.request
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
BANK = ROOT / "app" / "questions" / "bank"
OUT = ROOT / "app" / "questions" / "i18n"
NAMES = {"ar": "Modern Standard Arabic"}


def translate(text: str, lang: str, model: str, url: str) -> str:
    payload = {
        "model": model,
        "stream": False,
        "think": False,
        "options": {"temperature": 0.1},
        "format": {
            "type": "object",
            "properties": {"text": {"type": "string"}},
            "required": ["text"],
        },
        "messages": [
            {
                "role": "system",
                "content": (
                    f"Translate this job-interview question into {NAMES[lang]}. Keep the exact "
                    "meaning and a professional, natural tone. Keep technical terms, product "
                    "names and code in English (Latin script), e.g. SQL, API, Docker, React. "
                    'Reply as JSON: {"text": "..."}'
                ),
            },
            {"role": "user", "content": text},
        ],
    }
    request = urllib.request.Request(  # noqa: S310 - fixed local Ollama URL given by the operator
        f"{url}/api/chat",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=300) as response:  # noqa: S310
        content = json.loads(response.read())["message"]["content"]
    return str(json.loads(content)["text"]).strip()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--lang", default="ar", choices=sorted(NAMES))
    parser.add_argument("--model", default="qwen3.5:4b")
    parser.add_argument("--url", default="http://localhost:11434")
    args = parser.parse_args()

    out_file = OUT / f"{args.lang}.yaml"
    existing = (
        (yaml.safe_load(out_file.read_text(encoding="utf-8")) or {}).get("questions", {})
        if out_file.exists()
        else {}
    )
    questions = {
        q["id"]: q["text"]
        for f in sorted(BANK.glob("*.yaml"))
        for q in yaml.safe_load(f.read_text(encoding="utf-8"))
    }
    result = dict(existing)
    todo = [qid for qid in questions if qid not in existing]
    for i, qid in enumerate(todo, start=1):
        result[qid] = translate(questions[qid], args.lang, args.model, args.url)
        print(f"[{i}/{len(todo)}] {qid}", file=sys.stderr)
    OUT.mkdir(exist_ok=True)
    header = (
        f"# {NAMES[args.lang]} versions of the curated question bank (app/questions/bank).\n"
        f"# Machine-translated with a local model ({args.model}) by scripts/translate_bank.py;\n"
        "# technical terms intentionally stay in English. Review status: not yet reviewed by a\n"
        "# native speaker. Corrections made here are kept when the script is re-run.\n"
    )
    body = yaml.safe_dump(
        {"questions": dict(sorted(result.items()))}, allow_unicode=True, sort_keys=False, width=1000
    )
    out_file.write_text(header + body, encoding="utf-8")
    print(f"wrote {len(result)} translations to {out_file}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
