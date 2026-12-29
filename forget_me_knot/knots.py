"""Finds the stories that talk about the same moment, and says why."""

from dataclasses import dataclass, field
from itertools import combinations

from .phrases import PHRASES, join_names
from .text import normalize, same_word, stem, terms

NAME_WEIGHT, WORD_WEIGHT, MIN_SCORE = 3, 1, 3


@dataclass
class Knot:
    story_ids: list
    topics: list                      # shown forms, strongest first
    keys: set = field(default_factory=set)


def ignored_words(event) -> set:
    """Names of the hosts and guests, and the words of the question, match everywhere: they tie nothing."""
    names = [*event.honorees, event.title, event.question, *(s.guest for s in event.stories)]
    return {form for name in names for w in normalize(name).split() for form in (w, stem(w))}


def story_terms(event, stories) -> dict:
    ignore = ignored_words(event)
    return {s.id: terms(s.words, ignore) for s in stories}


def shared(a: dict, b: dict) -> list:
    """[(weight, shown, {keys})] for each word two stories have in common."""
    out = []
    for key_a, (shown, name_a) in a.items():
        for key_b, (shown_b, name_b) in b.items():
            if same_word(key_a, key_b):
                is_name = name_a or name_b
                out.append((NAME_WEIGHT if is_name else WORD_WEIGHT,
                            shown if name_a or not name_b else shown_b, {key_a, key_b}))
                break
    return sorted(out, key=lambda m: (-m[0], m[1]))


def find_knots(event, stories=None) -> list:
    stories = event.approved() if stories is None else stories
    by_story = story_terms(event, stories)
    # A word that most guests say describes the party, not one moment.
    counts = {}
    for found in by_story.values():
        for key in found:
            counts[key] = counts.get(key, 0) + 1
    if len(stories) >= 5:
        common = {k for k, n in counts.items() if n > len(stories) * 0.6}
        by_story = {sid: {k: v for k, v in f.items() if k not in common} for sid, f in by_story.items()}

    pairs = []
    for a, b in combinations([s.id for s in stories], 2):
        matches = shared(by_story[a], by_story[b])
        score = sum(m[0] for m in matches)
        if score >= MIN_SCORE:
            pairs.append((score, a, b, matches))
    knots, used = [], set()
    for _, a, b, matches in sorted(pairs, key=lambda p: -p[0]):
        if a in used and b in used:
            continue
        if a not in used and b not in used:
            knots.append(Knot([a, b], [m[1] for m in matches[:3]], set().union(*(m[2] for m in matches))))
            used |= {a, b}
            continue
        # A third story joins only if it shares the knot's own words: no chains.
        new = b if a in used else a
        for knot in knots:
            if (a if new == b else b) in knot.story_ids:
                own = [m for m in matches if m[2] & knot.keys]
                if sum(m[0] for m in own) >= MIN_SCORE:
                    knot.story_ids.append(new)
                    used.add(new)
                    knot.topics = [m[1] for m in own[:3]]
                    knot.keys = set().union(*(m[2] for m in own))
    order = {s.id: i for i, s in enumerate(stories)}
    for knot in knots:
        knot.story_ids.sort(key=order.get)
    return knots


def loose_threads(event, limit=3) -> list:
    """Names only one guest mentioned: what the agent asks the next guest about."""
    stories = event.approved()
    by_story = story_terms(event, stories)
    tied = {sid for k in find_knots(event) for sid in k.story_ids}
    out = []
    for s in reversed(stories):
        if s.id not in tied:
            out += [{"word": shown, "guest": s.guest} for shown, is_name in by_story[s.id].values() if is_name][:1]
    return out[:limit]


def follow_up(event, story) -> str:
    phrases = PHRASES[event.lang]
    if story.takes[0].duration < 12:
        return phrases["follow_short"]
    names = [shown for shown, is_name in terms(story.words, ignored_words(event)).values() if is_name]
    if names:
        return phrases["follow_name"].format(word=names[0])
    if not event.honorees:
        return phrases["follow_all"]
    key = "follow_faces" if len(event.honorees) > 1 else "follow_face"
    return phrases[key].format(who=join_names(event.honorees, event.lang))
