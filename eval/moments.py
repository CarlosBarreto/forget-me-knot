"""Do two guests tell the same moment? Compares shared words and Gemini on 32 invented parties, 16 in each language.

Another model wrote them without seeing the rules or the prompt: 27 pairs tell the same moment in different words, and most
parties also hold a decoy, such as two trips to one city in different years. The prompt was adjusted with the first 16
parties ("seen"); the other 16 were not used. Gemini needs the Sprite's connector:  python eval/moments.py gemini-3.5-flash-lite
"""

import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from itertools import combinations
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
from forget_me_knot import connectors  # noqa: E402
from forget_me_knot.knots import checked_moments, shared_words  # noqa: E402
from forget_me_knot.models import Event, Story, Take, Word  # noqa: E402

PARTIES = json.loads(Path(__file__).with_name("parties.json").read_text("utf-8"))


def stories(party):
    return [Story(s["id"], "", s["guest"], "", approved=True, takes=[
        Take("", 0, [Word(w, i * .4, i * .4 + .3) for i, w in enumerate(s["text"].split())])]) for s in party["stories"]]


def by_words(party):
    kind = "birthday" if party["honorees"] else "together"
    event = Event("x", "", kind, party["event"], party["honorees"], party["lang"], "", question=party["question"])
    return [k.story_ids for k in shared_words(event, stories(party))], 0


def by_gemini(reader):
    def ask(party):
        start, told = time.time(), stories(party)
        found = reader.same(party["question"], {str(n): s.takes[0].transcript for n, s in enumerate(told, 1)},
                            party["lang"], party["honorees"])
        return [list(m) for m in checked_moments({str(n): s for n, s in enumerate(told, 1)}, found)], time.time() - start
    return ask


def pairs(groups):
    return {tuple(sorted(pair)) for group in groups for pair in combinations(group, 2)}


def report(name, find):
    with ThreadPoolExecutor(4) as pool:
        got = list(pool.map(find, PARTIES))
    print(name, f"slowest {max(t for _, t in got):.1f} s")
    for part, some in (("seen", range(16)), ("new", range(16, 32))):
        want = {(i, p) for i in some for p in pairs(PARTIES[i]["groups"])}
        tied = {(i, p) for i in some for p in pairs(got[i][0])}
        print(f"  {part}: tied {len(want & tied)} of {len(want)}, tied by mistake {len(tied - want)}")


if __name__ == "__main__":
    report("shared words", by_words)
    if sys.argv[1:]:
        report(sys.argv[1], by_gemini(connectors.Gemini(connectors.connections()["gemini"], sys.argv[1])))
