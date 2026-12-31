"""Cuts the episode. Rules pick every clip and write down the reason."""

from dataclasses import asdict, dataclass, field

from .knots import find_knots, ignored_words
from .phrases import PHRASES, join_names
from .text import same_word, terms

EPISODE_SECONDS = 180
MIN_CLIP, MAX_CLIP = 10.0, 40.0
PAUSE_BREAK = 0.9
SHORTEST_EXTRA = 4.0       # a second answer has to say something, unless that is all there was
BREATH = 0.45
HOST_CHARS_PER_SECOND = 14


@dataclass
class Segment:
    kind: str                # "host" or "clip"
    text: str
    seconds: float
    story_id: str = ""
    media: str = ""
    start: float = 0.0
    end: float = 0.0
    reason: str = ""
    words: list = field(default_factory=list)      # [[word, seconds from the start of the clip]]


def sentences(words) -> list:
    out, current = [], []
    for i, word in enumerate(words):
        current.append(word)
        gap = words[i + 1].start - word.end if i + 1 < len(words) else 0
        if word.text.rstrip("\"'»)").endswith((".", "?", "!", "…")) or gap > PAUSE_BREAK:
            out.append(current)
            current = []
    return out + ([current] if current else [])


def best_clip(takes, keys, max_seconds, ignore, whole=False):
    """The run of whole sentences with most shared words, then most names, then earliest."""
    best = None
    for take in takes:
        parts = sentences(take.words)
        for i in range(len(parts)):
            for j in range(i, len(parts)):
                run = [w for part in parts[i:j + 1] for w in part]
                seconds = run[-1].end - run[0].start
                if seconds > max_seconds and j > i:
                    break
                cut = seconds > max_seconds
                if cut and whole:
                    break
                if cut:                            # one endless sentence: cut between words
                    run = [w for w in run if w.end - run[0].start <= max_seconds] or run[:1]
                    seconds = run[-1].end - run[0].start
                found = terms(run, ignore)
                hits = sum(any(same_word(k, key) for key in keys) for k in found)
                names = sum(is_name for _, is_name in found.values())
                score = (hits, min(seconds, max_seconds) >= MIN_CLIP, names, seconds)
                if best is None or score > best[0]:
                    best = (score, take, run)
                if cut:
                    break
    return best and (best[1], best[2])


def length(run) -> float:
    return run[-1].end - run[0].start


def mentions(run, keys, ignore) -> bool:
    return any(same_word(k, key) for k in terms(run, ignore) for key in keys)


def clips_of(story, keys, share, ignore) -> list:
    """[(take, run)]: the answer to the question goes first, then what they added, if it fits in their share."""
    takes = story.told
    first, more = best_clip(takes[:1], keys, share, ignore), takes[1:]
    if not more:
        return [first]
    if keys and not mentions(first[1], keys, ignore) and mentions(more[0].words, keys, ignore):
        # The shared moment is only in the second answer: it has to be heard, so it chooses its place first.
        if share < 2 * MIN_CLIP:
            return [best_clip(more, keys, share, ignore)]
        second = best_clip(more, keys, share / 2, ignore)
        return [best_clip(takes[:1], keys, share - length(second[1]) - BREATH, ignore), second]
    second = best_clip(more, keys, share - length(first[1]) - BREATH, ignore, whole=True)
    if second and (length(second[1]) >= SHORTEST_EXTRA or len(second[1]) == len(second[0].words)):
        return [first, second]
    return [first]


def host(text) -> Segment:
    return Segment("host", text, len(text) / HOST_CHARS_PER_SECOND)


def cut_episode(event, budget=EPISODE_SECONDS) -> dict:
    stories = {s.id: s for s in event.approved() if s.words}
    skipped = [{"guest": s.guest, "reason": "not_approved"} for s in event.stories if not s.approved]
    skipped += [{"guest": s.guest, "reason": "no_words"} for s in event.approved() if not s.words]
    if not stories:
        return {"segments": [], "skipped": skipped, "knots": [], "budget": budget}
    say, ignore = PHRASES[event.lang], ignored_words(event)
    knots = sorted(find_knots(event, list(stories.values())), key=lambda k: (not k.said, -len(k.story_ids)))
    tied = {sid for k in knots for sid in k.story_ids}

    intro = host(say["intro"].format(title=event.title))
    every = join_names([s.guest for s in stories.values()], event.lang)
    left = budget - intro.seconds - len(say["outro"].format(names=every)) / HOST_CHARS_PER_SECOND
    # Every guest gets the same share, so a long talker cannot push out a shy one.
    share = max(MIN_CLIP, min(MAX_CLIP, left / len(stories) - 4))
    segments, heard = [intro], []

    groups = [(k, [stories[i] for i in k.story_ids]) for k in knots]
    groups += [(None, [s]) for s in stories.values() if s.id not in tied]
    for knot, members in groups:
        block = []
        for story in members:
            keys, clips = knot.keys_of(story.id, ignore) if knot else set(), []
            for take, run in clips_of(story, keys, share, ignore):
                reason = "follow" if take is not story.takes[0] else "answer" if knot else "solo"
                if mentions(run, keys, ignore):
                    reason = "moment:" + knot.said[story.id] if knot.said else "knot:" + ", ".join(knot.topics)
                clips.append(Segment("clip", " ".join(w.text for w in run), length(run), story.id, take.media,
                                     run[0].start, run[-1].end, reason,
                                     [[w.text, round(w.start - run[0].start, 2)] for w in run]))
            block.append(clips)
        # A knot needs at least two voices; if only part fits, keep the ones that do.
        kept, used = [], 0.0
        for clips in block:
            needs = sum(c.seconds for c in clips) + 4
            if used + needs <= left:
                kept.append(clips)
                used += needs
            else:
                skipped.append({"guest": stories[clips[0].story_id].guest, "reason": "no_room"})
        if not kept:
            continue
        names = [stories[clips[0].story_id].guest for clips in kept]
        for i, clips in enumerate(kept):
            if i:
                line = say["next"].format(name=names[i])
            elif knot and len(kept) > 1:
                line = say["moment" if knot.said else "knot"].format(names=join_names(names, event.lang), topic=knot.topics[0], first=names[0])
            else:
                line = say["solo"].format(name=names[0])
                for n, clip in enumerate(clips):
                    clip.reason = "follow" if n else "solo"
            segments += [host(line), *clips]
        heard += names
        left -= used
    if heard:
        segments.append(host(say["outro"].format(names=join_names(dict.fromkeys(heard), event.lang))))
    return {"segments": [asdict(s) for s in segments] if heard else [], "skipped": skipped, "budget": budget,
            "knots": [k.to_dict() for k in knots]}
