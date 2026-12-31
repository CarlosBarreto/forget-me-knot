"""Compares the rules and Gemini on 120 invented answers, 60 in Spanish and 60 in English.

Another model wrote them without seeing the rules or the prompt. Half of them ("seen") were used to widen the rules; the
other half ("new") were not. Gemini needs the Sprite's connector:  python eval/measure.py gemini-3.5-flash-lite
"""

import collections
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
from forget_me_knot import connectors  # noqa: E402
from forget_me_knot.interview import read_answer  # noqa: E402
from forget_me_knot.models import Event, Word  # noqa: E402
from forget_me_knot.text import own_words  # noqa: E402

DATA = json.loads(Path(__file__).with_name("answers.json").read_text("utf-8"))


def words(d):
    return [Word(w, i * .4, i * .4 + .3) for i, w in enumerate(d["text"].split())]


def rules(d):
    kind = "birthday" if d["honorees"] else "together"
    return read_answer(Event("x", "", kind, "Party", d["honorees"], d["lang"], "", question=d["question"]), words(d))


def report(name, got, note=""):
    seen, score = collections.Counter(), collections.defaultdict(lambda: [0, 0])
    for d, kind in zip(DATA, got):
        seen[d["lang"], d["kind"]] += 1
        part = "seen" if seen[d["lang"], d["kind"]] % 2 else "new"
        for key in ((part, "all"), (part, d["kind"])):
            score[key][1] += 1
            score[key][0] += ("vague" if kind == "done" else kind) == d["kind"]
    print(name, note)
    print("  " + ", ".join(f"{part} {kind} {a}/{b}" for (part, kind), (a, b) in sorted(score.items())), flush=True)


def ask(reader, d):
    start = time.time()
    try:
        told = reader.read(d["question"], d["text"], d["lang"])
        return told.get("kind"), told.get("quote") or "", time.time() - start
    except (connectors.ConnectorError, ValueError) as error:
        return "error", str(error)[:160], time.time() - start


def main():
    report("rules", [rules(d) for d in DATA])
    for model in sys.argv[1:]:
        reader = connectors.Gemini(connectors.connections()["gemini"], model)
        with ThreadPoolExecutor(6) as pool:
            out = list(pool.map(lambda d: ask(reader, d), DATA))
        times, failed = sorted(o[2] for o in out), {o[1] for o in out if o[0] == "error"}
        report(model, [o[0] for o in out], f"median {times[60]:.1f} s, worst {times[-1]:.1f} s, errors {failed or 0}")
        for d, (kind, quote, _) in zip(DATA, out):
            if kind != d["kind"]:
                print(f"   {d['kind']} -> {kind}: {d['text']}")
            elif quote:
                print(f"   “{own_words(words(d), quote)}”" if own_words(words(d), quote) else f"   dropped, never said: “{quote}”")


if __name__ == "__main__":
    main()
