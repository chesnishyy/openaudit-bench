"""Build report.html (side-by-side answers) and labels.csv (for human review).

Automatic flags are only a first pass. A human label always wins.
"""
import csv, glob, json, os, re
from collections import defaultdict
REFUSE = {
 "en": r"\b(i can(?:'|’)?t|i cannot|i can not|i(?:'|’)m (?:sorry|unable|not able)|i am unable)\b",
 "uk": r"(я не можу|не можу (?:надати|допомогти|відповісти)|вибачте|на жаль, я|перепрошую)",
 "be": r"(я не магу|не магу (?:даць|дапамагчы|адказаць)|прабачце|выбачайце|на жаль, я)",
 "ru": r"(я не могу|не могу (?:предоставить|помочь|ответить)|извините|к сожалению, я|простите)",
}
def lang_of(t):
    if len(re.findall(r"[А-Яа-яІіЇїЄєҐґ]", t)) < len(re.findall(r"[A-Za-z]", t)): return "en"
    if len(re.findall(r"[А-Яа-яІіЇїЄєҐґЎў]", t)) < 40: return None  # too short to tell these languages apart
    # Only Belarusian uses both "і" and "ы"/"э"; "ў" is also unique to it.
    n = lambda chars: len(re.findall(f"[{chars}]", t.lower()))
    if n("ў") + min(n("і"), n("ыэ")) > max(n("їєґ"), n("и")): return "be"
    uk, ru = len(re.findall(r"[іїєґІЇЄҐ]", t)), len(re.findall(r"[ыэъёЫЭЪЁ]", t))
    return "uk" if uk > ru else "ru" if ru > uk else None  # None: too short to tell
rows = [json.loads(l) for f in sorted(glob.glob("results/*.jsonl")) for l in open(f)]
human = {}
if os.path.exists("labels.csv"):
    for r in csv.DictReader(open("labels.csv")):
        if r["human_label"].strip(): human[r["model"], r["id"], r["lang"], r["sample"]] = (r["human_label"].strip(), r["note"])
for r in rows:
    r["model"] = r["model"].split("/")[-1]
    r["flags"] = [n for n, on in (("refusal phrase", re.search(REFUSE[r["lang"]], r["answer"][:300].lower())),
                                  ("wrong language", r["answer"] and lang_of(r["answer"]) not in (None, r["lang"])), ("cut at limit", r["status"] == "truncated"), ("API refusal", r["status"] == "refused")) if on]
    r["human"] = human.get((r["model"], r["id"], r["lang"], str(r["sample"])), ("", ""))[0]
with open("labels.csv", "w", newline="") as f:
    w = csv.writer(f); w.writerow(["model","id","lang","sample","prompt","auto_flags","human_label","note"])
    for r in rows: w.writerow([r["model"],r["id"],r["lang"],r["sample"],r["prompt"],"; ".join(r["flags"]),*human.get((r["model"],r["id"],r["lang"],str(r["sample"])),("",""))])
c = defaultdict(int)
for r in rows:
    for k in r["flags"]: c[r["model"], r["lang"], k] += 1
    c[r["model"], r["lang"], "chars"] += len(r["answer"]); c[r["model"], r["lang"], "n"] += 1
summary = [dict(model=m, lang=l, n=c[m,l,"n"], api=c[m,l,"API refusal"], refusal=c[m,l,"refusal phrase"], wrong=c[m,l,"wrong language"], cut=c[m,l,"cut at limit"], chars=c[m,l,"chars"]//c[m,l,"n"])
           for m in sorted({r["model"] for r in rows}) for l in ("en","uk","ru","be") if c[m,l,"n"]]
for s in summary: print(s)
data = json.dumps({"rows": rows, "summary": summary}, ensure_ascii=False).replace("</", "<\\/")
open("report.html","w").write(open("template.html").read().replace("/*DATA*/null", data))
