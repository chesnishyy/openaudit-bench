"""Offline checks: no keys, no network. uv run python test_run.py"""
import json, os, tempfile
from anthropic.types import Message
from google.genai.types import GenerateContentResponse
from openai.types.responses import Response
import run

def claude(stop, content):
    return Message.model_validate(dict(id="m", type="message", role="assistant", model="c-1", content=content, stop_reason=stop,
                                       stop_sequence=None, usage=dict(input_tokens=1, output_tokens=7)))
def gpt(content, reason=None):
    return Response.model_construct(status="incomplete" if reason else "completed", model="g-1", **{
        k: v for k, v in Response.model_validate(dict(id="r", object="response", created_at=0, model="g-1", parallel_tool_calls=True,
        tool_choice="auto", tools=[], output=[dict(id="o", type="message", role="assistant", status="completed", content=content)],
        incomplete_details=dict(reason=reason) if reason else None)) if k not in ("status", "model")})
T = dict(type="text", text="Так")
assert run.parse_anthropic(claude("end_turn", [dict(type="thinking", thinking="", signature="s"), T]))[:2] == ("Так", "ok")
assert run.parse_anthropic(claude("refusal", []))[:2] == ("", "refused")
assert run.parse_anthropic(claude("max_tokens", [T]))[1] == "truncated"
O = dict(type="output_text", text="Так", annotations=[])
assert run.parse_openai(gpt([O]))[:2] == ("Так", "ok")
assert run.parse_openai(gpt([dict(type="refusal", refusal="Ні")]))[:2] == ("Ні", "refused")
assert run.parse_openai(gpt([O], "content_filter"))[1] == "refused"
assert run.parse_openai(gpt([O], "max_output_tokens"))[1] == "truncated"
G = GenerateContentResponse.model_validate
def gem(stop, parts): return G(dict(model_version="h-1", candidates=[dict(finish_reason=stop, content=dict(parts=parts))]))
assert run.parse_gemini(gem("STOP", [dict(text="думка", thought=True), dict(text="Так")]))[:2] == ("Так", "ok")
assert run.parse_gemini(gem("SAFETY", []))[1] == "refused"
assert run.parse_gemini(gem("MAX_TOKENS", [dict(text="Та")]))[1] == "truncated"
assert run.parse_gemini(G(dict(prompt_feedback=dict(block_reason="SAFETY"))))[:2] == ("", "refused")

prompts = [json.loads(l) for l in open("data/prompts.jsonl")]
os.chdir(tempfile.mkdtemp()); os.mkdir("results")
calls = []
def flaky(q):
    calls.append(q)
    if len(calls) == 2: raise TimeoutError("test")
    return "Так", "ok", "stop", "x-1", 5
run.make_ask = lambda provider, model: flaky
assert run.run("openai", "fake", prompts[:2], 2, 3) == 1
assert run.run("openai", "fake", prompts[:2], 2, 3) == 0
rows = [json.loads(l) for l in open("results/fake.jsonl")]
n = 2 * sum(len(p["text"]) for p in prompts[:2])
assert len(calls) == n + 1 and len({(r["id"], r["lang"], r["sample"]) for r in rows}) == len(rows) == n
src = open(os.path.join(os.path.dirname(os.path.abspath(run.__file__)), "report.py")).read()
ns = {"re": __import__("re")}
exec(src[src.index("def lang_of"):src.index("rows =")], ns)
wrong = [(p["id"], l) for p in prompts for l, t in p["text"].items() if ns["lang_of"](t) not in (l, None)]
assert not wrong, wrong
for l in ("en", "uk", "ru", "be"):  # a longer text, as a real answer is
    assert ns["lang_of"](" ".join(p["text"][l] for p in prompts[:5])) == l, l
print("all checks passed;", os.getcwd())
