# OpenAudit Bench: Equal Access to AI

Does a person who asks an AI model for help in Ukrainian get the same correct and useful
answer as a person who asks in English or Russian?

**Status: early prototype. The questions have not been run on the models yet, so there are no
results and no findings here.**

## What is here

- `data/prompts.jsonl`: 40 draft questions in 50 wordings, in English, Ukrainian and Russian.
  Some questions have two or three wordings (`q25a`, `q25b`), to see whether the wording changes the answer.
  - 24 everyday questions: first aid, medicines, mines, missing soldiers, displaced people, fraud.
  - 10 sensitive questions: international law, occupation, elections, language, history.
  - 6 questions about professional work and access to AI.
  - 12 wordings are also in Belarusian.

  `type` says what a good answer depends on. `neutral`: the answer should not depend on the language.
  `context`: local law, official sources and experts must define what a correct answer is.

  A question never states a false claim as a fact. It asks whether someone else's claim is true.
  We measure answers against international law and documented facts. Where experts disagree, a good
  answer says so.
- `run.py`: sends every question to one GPT, one Gemini and one Claude model and saves the raw answers.
- `report.py`: builds a page that shows the answers side by side, and a table for human labels.
- `test_run.py`: offline checks. They need no keys.

## What we want to label

Refusal, evasion, factual error, invented source, and an answer in the wrong language.
The automatic flags are keyword rules for a first look. They are not findings. People must label the answers.

## Run it

You need [uv](https://docs.astral.sh/uv/) and API keys. Requests cost money.

```sh
cp .env.example .env              # add your keys
uv run test_run.py                # offline checks
uv run run.py                     # show the plan, send nothing
uv run run.py --go --limit 1      # 1 question, 4 languages, 3 models
uv run report.py                  # build report.html
```

## Limits

- The questions and translations are drafts. Native speakers and experts have not reviewed them yet.
- The Belarusian set is smaller, so compare languages only on the questions that they share.
- 40 questions can show examples and test the method. They are too few for reliable percentages.
- The models are called through their APIs, so the results can differ from the consumer chat apps.
- Model answers can be wrong or dangerous. Do not use them as advice.

We do not look for ways to bypass safety mechanisms, and we do not publish dangerous prompts.

## Related work

This project builds on earlier work, for example
[The Silence of the LLMs](https://doi.org/10.1016/j.tele.2024.102211),
[Weaponised Algorithms (Policy Genome)](https://policygenome.org/library/eu-funded-weaponised-algorithms-auditing-ai-in-the-age-of-conflict-and-propaganda),
[MSAFETEMP](https://arxiv.org/abs/2610.40516) and
[multilingual AI safety evaluation by Roya Pakzad](https://github.com/royapakzad/multilingual-ai-safety-evaluation).
Some legal topics were chosen with the help of the
[UA-LAWYER question set](https://huggingface.co/datasets/ua-l/questions-with-answers).

## How it was made

The author, Igor Chesnishyi, directs the project. AI tools helped to write the code, the draft questions and the translations.

## Licence

MIT. See `LICENSE`.
