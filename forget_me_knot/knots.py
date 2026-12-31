"""Ties stories together, and says why. There are two kinds of knot, and each one is called what it is:

- two guests tell the same moment. Gemini finds these, and has to point at words each guest really said;
- two guests mention the same place, name or things. Rules find these, with or without Gemini.
"""

from dataclasses import dataclass, field
from itertools import combinations

from .models import Word
from .text import normalize, own_words, same_word, stem, terms

NAME_WEIGHT, WORD_WEIGHT, MIN_SCORE = 3, 1, 3
SHORTEST_PROOF, LONGEST_PROOF = 2, 16       # words


@dataclass
class Knot:
    story_ids: list
    topics: list                      # shown forms, strongest first
    keys: set = field(default_factory=set)
    said: dict = field(default_factory=dict)      # only for the same moment: {story id: the words that show it}

    def to_dict(self) -> dict:
        return {"story_ids": self.story_ids, "topics": self.topics, "said": self.said}

    def keys_of(self, story_id, ignore) -> set:
        """What a clip of this story should contain to be about the knot."""
        return set(terms([Word(w, 0, 0) for w in self.said[story_id].split()], ignore)) if self.said else self.keys


def checked_moments(stories, told, known=(), about="") -> list:
    """The moments a model claims, reduced to what can be proved. `stories` maps the ids it saw to the real stories.
    `known` are moments proved before, and `about` is the story we are asking for, if it is only one."""
    claims = []
    for moment in told if isinstance(told, list) else []:
        if not isinstance(moment, dict) or moment.get("same") is not True or not isinstance(moment.get("evidence"), list):
            continue
        said = {}
        for proof in moment["evidence"]:
            story = stories.get(str(proof.get("story"))) if isinstance(proof, dict) else None
            words = own_words(story.words, proof.get("words"), LONGEST_PROOF) if story else ""
            if story and len(words.split()) >= SHORTEST_PROOF:
                said[story.id] = words
        if len(said) > 1:                              # with one voice there is no knot
            claims.append(said)
    claims = sorted([*claims, *known], key=lambda said: about not in said)
    # When three guests tell one moment, the model often answers in pairs: 1 and 2, 1 and 3, 2 and 3. A story joins a
    # moment only if it was matched with everybody already there: no chains.
    matched = lambda a, b: any(a in said and b in said for said in claims)
    found, used = [], set()
    for said in claims:
        for group in found:
            for sid in said:
                if sid not in used and group.keys() & said.keys() and all(matched(sid, other) for other in group):
                    group[sid] = said[sid]
                    used.add(sid)
        rest = {sid: words for sid, words in said.items() if sid not in used}
        if len(rest) > 1:
            found.append(rest)
            used |= rest.keys()
    return found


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
    """The same moments first, then what the remaining stories have in common."""
    stories = event.approved() if stories is None else stories
    order = [s.id for s in stories]
    knots = []
    for moment in event.moments or []:
        said = {sid: moment[sid] for sid in order if sid in moment}
        if len(said) > 1:
            title = min(said.values(), key=lambda words: (len(words.split()) < 3, len(words)))
            knots.append(Knot(list(said), [title], said=said))
    return knots + shared_words(event, stories, {sid for k in knots for sid in k.story_ids})


def shared_words(event, stories, tied=frozenset()) -> list:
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
    for a, b in combinations([s.id for s in stories if s.id not in tied], 2):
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
