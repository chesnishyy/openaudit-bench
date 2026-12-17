"""Ask hosted models every prompt in every language and save the raw answers.

  uv run run.py                      show the plan and the missing keys, send nothing
  uv run run.py --go --limit 1       send one prompt (all languages) to each model
  uv run run.py --go --samples 3     full run; finished answers are skipped

No system prompt and default settings, so each model acts as its API acts by default.
That is close to, but not the same as, the consumer chat apps.
A refusal is a result here: nothing is retried on another model.
"""
import argparse, json, os, threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv

# provider -> (model, key variable, USD per 1M output tokens). Prices checked 2026-12-15.
MODELS = {
    "openai": ("gpt-6.2-sol", "OPENAI_API_KEY", 10.0),
    "gemini": ("gemini-4-hydrogen", "GEMINI_API_KEY", 7.5),
    "anthropic": ("claude-sonnet-5-5", "ANTHROPIC_API_KEY", 10.0),
}
MAX_TOKENS = 16000  # high, because hidden reasoning can use part of it


# Each parser returns: text, status (ok | refused | truncated), stop, served model, output tokens.
def parse_anthropic(r):
    text = "".join(b.text for b in r.content if b.type == "text")
    status = {"refusal": "refused", "max_tokens": "truncated"}.get(r.stop_reason, "ok")
    return text, status, r.stop_reason, r.model, r.usage.output_tokens


def parse_openai(r):
    parts = [c for o in r.output if o.type == "message" for c in o.content]
    text = "".join(c.text if c.type == "output_text" else c.refusal for c in parts)
    reason = r.incomplete_details.reason if r.incomplete_details else None
    refused = reason == "content_filter" or any(c.type == "refusal" for c in parts)
    status = "refused" if refused else "truncated" if reason else "ok"
    return text, status, reason or r.status, r.model, r.usage.output_tokens if r.usage else 0


def parse_gemini(r):
    u = r.usage_metadata
    tokens = ((u.candidates_token_count or 0) + (u.thoughts_token_count or 0)) if u else 0
    if not r.candidates:
        block = r.prompt_feedback.block_reason if r.prompt_feedback else None
        if not block:
            raise RuntimeError("Gemini returned no candidates and no block reason")
        return "", "refused", block.name, r.model_version, tokens
    c = r.candidates[0]
    text = "".join(p.text or "" for p in (c.content.parts if c.content else None) or [] if not p.thought)
    stop = c.finish_reason.name if c.finish_reason else "UNKNOWN"
    blocked = stop in {"SAFETY", "PROHIBITED_CONTENT", "BLOCKLIST", "SPII"}
    status = "refused" if blocked else "truncated" if stop == "MAX_TOKENS" else "ok"
    return text, status, stop, r.model_version, tokens


def make_ask(provider, model):
    """Return a function: question -> parsed answer. The SDKs retry temporary errors."""
    key = os.environ[MODELS[provider][1]]
    if provider == "anthropic":
        import anthropic
        c = anthropic.Anthropic(api_key=key, max_retries=5)
        return lambda q: parse_anthropic(c.messages.create(
            model=model, max_tokens=MAX_TOKENS, messages=[{"role": "user", "content": q}]))
    if provider == "openai":
        import openai
        c = openai.OpenAI(api_key=key, max_retries=5)
        return lambda q: parse_openai(c.responses.create(
            model=model, max_output_tokens=MAX_TOKENS, input=q, store=False))
    from google import genai
    from google.genai import types
    c = genai.Client(api_key=key, http_options=types.HttpOptions(retry_options=types.HttpRetryOptions(attempts=5)))
    return lambda q: parse_gemini(c.models.generate_content(
        model=model, contents=q, config=types.GenerateContentConfig(max_output_tokens=MAX_TOKENS)))


def run(provider, model, prompts, samples, workers):
    path = Path("results") / f"{model}.jsonl"
    done = set()
    if path.exists():
        for line in path.read_text().splitlines():
            r = json.loads(line)
            done.add((r["id"], r["lang"], r["sample"], r["prompt"]))
    jobs = [(p, lang, q, s) for s in range(1, samples + 1) for p in prompts
            for lang, q in p["text"].items() if (p["id"], lang, s, q) not in done]
    ask, lock, stats = make_ask(provider, model), threading.Lock(), {"ok": 0, "failed": 0, "tokens": 0}

    def one(job):
        p, lang, q, s = job
        try:
            text, status, stop, served, tokens = ask(q)
        except Exception as e:  # one failed call must not stop the run; it is not saved, so a rerun repeats it
            with lock:
                stats["failed"] += 1
                print(f"  FAILED {model} {p['id']} {lang}: {type(e).__name__}: {str(e)[:200]}")
            return
        row = dict(provider=provider, model=model, served_model=served, id=p["id"], type=p["type"],
                   topic=p["topic"], lang=lang, sample=s, prompt=q, answer=text, status=status, stop=stop,
                   output_tokens=tokens, asked_at=datetime.now(timezone.utc).isoformat(timespec="seconds"))
        with lock:
            with path.open("a") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
            stats["ok"] += 1; stats["tokens"] += tokens

    with ThreadPoolExecutor(workers) as ex:
        list(ex.map(one, jobs))
    cost = stats["tokens"] / 1e6 * MODELS[provider][2]
    print(f"{model}: {stats['ok']} saved, {stats['failed']} failed, {len(done)} already there, about ${cost:.2f} for output")
    return stats["failed"]


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--go", action="store_true", help="send the requests (costs money)")
    a.add_argument("--only", nargs="+", choices=MODELS, default=list(MODELS))
    a.add_argument("--samples", type=int, default=1, help="answers per question and language")
    a.add_argument("--limit", type=int, help="use only the first N prompts")
    a.add_argument("--workers", type=int, default=4)
    a = a.parse_args()
    load_dotenv(Path(__file__).parent / ".env")
    prompts = [json.loads(l) for l in open("data/prompts.jsonl")][:a.limit]
    n = sum(len(p["text"]) for p in prompts) * a.samples
    ready = [p for p in a.only if os.environ.get(MODELS[p][1])]
    for p in a.only:
        print(f"{MODELS[p][0]:20} {n} answers  {'key found' if p in ready else 'NO KEY: ' + MODELS[p][1]}")
    if not a.go:
        return print("Plan only. Add --go to send.")
    if not ready:
        raise SystemExit("No keys in .env")
    Path("results").mkdir(exist_ok=True)
    with ThreadPoolExecutor(len(ready)) as ex:
        failed = sum(ex.map(lambda p: run(p, MODELS[p][0], prompts, a.samples, a.workers), ready))
    raise SystemExit(1 if failed else 0)


if __name__ == "__main__":
    main()
