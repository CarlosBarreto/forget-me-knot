"""The agent: receives stories, interviews each guest, ties knots, cuts the episode, files the album."""

import hashlib
import hmac
import json
import os
import re
import secrets
import shutil
import threading
import time
from collections import defaultdict, deque
from datetime import datetime, timezone
from pathlib import Path

from .audio import cut, level, read_wav, seconds, silence, write_wav
from .connectors import ConnectorError
from .covers import COVERS, cover_of
from .editor import cut_episode
from .interview import ANSWERS, next_question, read_answer
from .knots import checked_moments, find_knots, ignored_words, loose_threads
from .models import WEAK, Event, Story, Take
from .phrases import KINDS, PHRASES, opening_question
from .text import normalize, own_words

MAX_TAKE_SECONDS = 125
MAX_STORIES = 60
KEEP_FREE = 2_000_000_000        # bytes of disk that uploads never touch
EVENTS_SHARE, TRY_SHARE = 0.75, 0.5      # nobody can use up the whole day: a quarter waits for the example, half for parties
SAFE_ID = re.compile(r"[A-Za-z0-9_-]{6,40}")


class Problem(Exception):
    def __init__(self, status, code):
        super().__init__(code)
        self.status, self.code = status, code


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def note_id(event_id: str) -> str:
    """Names the event in a public post. It cannot be turned back into the link that opens the album."""
    return digest(f"note|{event_id}")[:20]


def clean(value, limit, required=True) -> str:
    if not isinstance(value, str):
        value = ""
    value = " ".join("".join(c for c in value if c.isprintable()).split())[:limit]
    if required and not value:
        raise Problem(400, "missing_field")
    return value


class Limits:
    """Each recording costs money, and the page is public."""

    def __init__(self, daily_minutes=120, per_visitor=120, window=3600):  # a whole party shares one wifi
        self.daily, self.per_visitor, self.window = daily_minutes * 60, per_visitor, window
        self.day, self.spent, self.tried = "", 0.0, 0.0      # seconds heard today: in events, and in the example
        self.visits, self.lock = defaultdict(deque), threading.Lock()

    def visit(self, who):
        with self.lock:
            stamp, seen = time.monotonic(), self.visits[who]
            while seen and stamp - seen[0] > self.window:
                seen.popleft()
            if len(seen) >= self.per_visitor:
                raise Problem(429, "too_many")
            seen.append(stamp)
            if len(self.visits) > 5000:
                self.visits = defaultdict(deque, {k: v for k, v in self.visits.items() if v and stamp - v[-1] < self.window})

    def spend(self, amount, trying=False):
        with self.lock:
            today = now()[:10]
            if today != self.day:
                self.day, self.spent, self.tried = today, 0.0, 0.0
            mine, share = (self.tried, TRY_SHARE) if trying else (self.spent, EVENTS_SHARE)
            if mine + amount > self.daily * share or self.spent + self.tried + amount > self.daily:
                raise Problem(429, "daily_limit")
            self._add(amount, trying)

    def refund(self, amount, trying=False):
        with self.lock:
            self._add(-amount, trying)

    def _add(self, amount, trying):
        if trying:
            self.tried = max(0.0, self.tried + amount)
        else:
            self.spent = max(0.0, self.spent + amount)


class Service:
    def __init__(self, root, speech, box=None, limits=None, box_for_all=False, reader=None):
        self.root = Path(root)
        (self.root / "events").mkdir(parents=True, exist_ok=True)
        self.speech, self.box, self.limits = speech, box, limits or Limits()
        self.box_for_all, self.reader = box_for_all, reader
        self.locks, self.guard = defaultdict(threading.RLock), threading.Lock()

    # -- storage ----------------------------------------------------------
    def _dir(self, event_id) -> Path:
        if not SAFE_ID.fullmatch(event_id or ""):
            raise Problem(404, "no_event")
        return self.root / "events" / event_id

    def lock(self, event_id):
        with self.guard:
            return self.locks[event_id]

    def load(self, event_id) -> Event:
        try:
            return Event.from_dict(json.loads((self._dir(event_id) / "event.json").read_text("utf-8")))
        except FileNotFoundError:
            raise Problem(404, "no_event") from None

    def save(self, event):
        path = self._dir(event.id) / "event.json"
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(event.to_dict(), ensure_ascii=False), "utf-8")
        os.replace(temporary, path)

    def _keep(self, event_id, data, suffix) -> str:
        if shutil.disk_usage(self.root).free < KEEP_FREE:
            raise Problem(507, "full")
        name = secrets.token_urlsafe(12) + suffix
        (self._dir(event_id) / name).write_bytes(data)
        return name

    def _drop(self, event_id, *names):
        for name in filter(None, names):
            (self._dir(event_id) / name).unlink(missing_ok=True)

    def media(self, event_id, name) -> Path:
        if not re.fullmatch(r"[A-Za-z0-9_-]{10,40}\.(wav|jpg)", name):
            raise Problem(404, "no_media")
        path = self._dir(event_id) / name
        if not path.is_file():
            raise Problem(404, "no_media")
        return path

    # -- event ------------------------------------------------------------
    def create_event(self, data) -> dict:
        kind, lang = data.get("kind"), data.get("lang")
        if kind not in KINDS or lang not in PHRASES:
            raise Problem(400, "bad_field")
        people = data.get("honorees") if kind != "together" else []      # an event about everybody
        if not isinstance(people, list) or not (kind == "together" or 1 <= len(people) <= 6):
            raise Problem(400, "missing_field")
        cover = data.get("cover") or ""
        if cover and cover not in COVERS:
            raise Problem(400, "bad_field")
        key = secrets.token_urlsafe(18)
        event = Event(secrets.token_urlsafe(8), digest(key), kind, clean(data.get("title"), 80),
                      [clean(p, 40) for p in people], lang, now(),
                      question=clean(data.get("question") or "", 120, required=False), cover=cover)
        self._dir(event.id).mkdir()
        self.save(event)
        return {"id": event.id, "key": key}

    def can_archive(self, event) -> bool:
        """On a public page anybody can be an organizer, and the Box account is not theirs."""
        return bool(self.box) and (self.box_for_all or event.box_allowed)

    def owner(self, event_id, key, writing=True) -> Event:
        event = self.load(event_id)
        if not hmac.compare_digest(event.key_hash, digest(key or "")):
            raise Problem(403, "not_owner")
        if writing and event.read_only:
            raise Problem(403, "read_only")
        return event

    # -- guests -----------------------------------------------------------
    def invitation(self, event_id) -> dict:
        event = self.load(event_id)
        # Something to say when trying the example: one word is enough only when words tie the knot.
        known = [k for k in find_knots(event) if not k.said] if event.read_only else []
        return {"hint": {"word": known[0].topics[0], "guests": self._guests(event, known[0])} if known else None,
                "id": event.id, "kind": event.kind, "title": event.title, "honorees": event.honorees,
                "lang": event.lang, "question": opening_question(event), "threads": loose_threads(event),
                "voices": len(event.approved()), "box": self.can_archive(event), "cover": cover_of(event),
                "note": note_id(event.id), "read_only": event.read_only, "max_seconds": 120,
                "reader": self.reader.name if self.reader else ""}

    @staticmethod
    def _guests(event, knot) -> list:
        return [s.guest for s in event.stories if s.id in knot.story_ids]

    def note(self, note) -> dict:
        """What a stranger sees when a guest posts that they left a story: no voices, no names, no way in."""
        found = next((d.name for d in (self.root / "events").iterdir() if note_id(d.name) == note), None)
        event = self.load(found)
        return {"title": event.title, "lang": event.lang, "cover": cover_of(event)}

    def start_story(self, event_id, data) -> dict:
        if data.get("consent") is not True:
            raise Problem(400, "consent")
        with self.lock(event_id):
            event = self.load(event_id)
            if event.read_only:
                raise Problem(403, "read_only")
            if sum(bool(s.takes) for s in event.stories) >= MAX_STORIES or len(event.stories) >= 5 * MAX_STORIES:
                raise Problem(429, "event_full")
            story = Story(secrets.token_urlsafe(8), secrets.token_urlsafe(18), clean(data.get("guest"), 40), now(),
                          clean(data.get("caption"), 120, required=False),
                          compare=bool(self.reader) and data.get("compare") is True)
            event.stories.append(story)
            self.save(event)
        return {"id": story.id, "token": story.token}

    def _story(self, event, story_id, token=None) -> Story:
        story = next((s for s in event.stories if s.id == story_id), None)
        if not story:
            raise Problem(404, "no_story")
        if token is not None and not hmac.compare_digest(story.token, token):
            raise Problem(403, "not_yours")
        return story

    def add_photo(self, event_id, story_id, token, data):
        if data[:3] != b"\xff\xd8\xff":
            raise Problem(400, "not_a_photo")
        with self.lock(event_id):
            event = self.load(event_id)
            story = self._story(event, story_id, token or "")
            if story.approved:
                raise Problem(409, "already_approved")
            old, story.photo = story.photo, self._keep(event_id, data, ".jpg")
            self.save(event)
        self._drop(event_id, old)
        return {"ok": True}

    def _listen(self, data, lang, trying=False):
        """(wav, seconds, words) of a recording, or the reason it cannot be used."""
        try:
            samples = read_wav(data)
        except ValueError:
            raise Problem(400, "not_audio") from None
        length = seconds(samples)
        if not 1 <= length <= MAX_TAKE_SECONDS:
            raise Problem(400, "bad_length")
        self.limits.spend(length, trying)
        wav = write_wav(samples)
        try:
            words = self.speech.transcribe(wav, lang)
        except ConnectorError as error:
            self.limits.refund(length, trying)               # nobody was heard: it does not count against the day
            print(f"transcribe failed: {error}", flush=True)
            raise Problem(502, "speech_down") from None
        if not words:
            raise Problem(422, "heard_nothing")
        return wav, length, words

    @staticmethod
    def _place(story, wanted) -> int:
        """Which take this is. A phone that lost the answer sends the same number again."""
        place = int(wanted) if wanted in ("1", "2", "3", "4") else len(story.takes) + 1
        new = place > len(story.takes)
        if story.approved or place > len(story.takes) + 1 or (new and story.takes and not story.question):
            raise Problem(409, "story_done")               # the interview is over when there is nothing left to ask
        return place

    def add_take(self, event_id, story_id, token, data, wanted=None) -> dict:
        event = self.load(event_id)
        story = self._story(event, story_id, token or "")
        place = self._place(story, wanted)
        reply = lambda s: {"transcript": s.takes[place - 1].transcript,
                           "question": s.question if place == len(s.takes) else s.takes[place].asked}
        if place <= len(story.takes) and self.media(event_id, story.takes[place - 1].media).read_bytes() == data:
            return reply(story)                        # we already have it: do not pay to hear it twice
        wav, length, words = self._listen(data, event.lang)
        asked = story.takes[place - 1].asked if place <= len(story.takes) else story.question
        kind, quote = self._judge(event, asked, words)
        with self.lock(event_id):                      # reload: transcribing took a while
            event = self.load(event_id)
            story = self._story(event, story_id, token or "")
            place = self._place(story, str(place))
            old = [t.media for t in story.takes[place - 1:place]]
            story.takes[place - 1:place] = [Take(self._keep(event_id, wav, ".wav"), length, words, kind, asked)]
            if place == len(story.takes):
                story.question = next_question(event, story, quote)
            self.save(event)
        self._drop(event_id, *old)
        return reply(story)

    def _judge(self, event, asked, words) -> tuple:
        """(kind, quote) of an answer. The model may only pick a label and point at words the guest really said."""
        kind = read_answer(event, words)
        if not self.reader:
            return kind, ""
        try:
            told = self.reader.read(asked or opening_question(event), " ".join(w.text for w in words), event.lang)
        except (ConnectorError, ValueError) as error:
            print(f"reader failed, rules answered: {error}", flush=True)
            return kind, ""
        if told.get("kind") in ANSWERS:                # it understands; the rules only know words
            kind = told["kind"]
        quote = own_words(words, told.get("quote")) if kind == "moment" else ""
        known = ignored_words(event)                   # "You mentioned Marta" at Marta's birthday says nothing
        return kind, "" if all(w in known for w in normalize(quote).split()) else quote

    def try_take(self, event_id, consent, data, before="") -> dict:
        """Lets anybody talk to the example. It answers as it would at a party and writes nothing down."""
        event = self.load(event_id)
        if not event.read_only:
            raise Problem(403, "not_example")
        if consent != "1":
            raise Problem(400, "consent")
        said = [Take("", 0, kind=k) for k in (before or "").split(",") if k in ANSWERS]     # nothing is kept: the phone reminds us
        _, length, words = self._listen(data, event.lang, trying=True)
        kind, quote = self._judge(event, "", words)
        story = Story("try", "", "", now(), takes=[*said, Take("", length, words, kind)], approved=True)
        alone = Story("try", "", "", now(), takes=story.takes[-1:], approved=True)
        everyone = [*event.approved(), alone]
        if kind not in WEAK and self.reader:
            event.moments = [m for m in self._same_moments(event, everyone, alone.id) or [] if alone.id in m]
        knots = [] if kind in WEAK else find_knots(event, everyone)
        knot = next((k for k in knots if alone.id in k.story_ids), None)
        return {"transcript": story.takes[-1].transcript, "question": next_question(event, story, quote), "kind": kind,
                "knot": {"topics": knot.topics, "guests": self._guests(event, knot), "mine": knot.said.get(alone.id, ""),
                         "theirs": [knot.said[i] for i in knot.said if i != alone.id]} if knot else None}

    def _same_moments(self, event, stories, about=""):
        """Asks which stories tell the same moment, without saying whose they are. None when nobody could answer."""
        numbered = {str(n): s for n, s in enumerate(stories, 1)}
        try:
            told = self.reader.same(opening_question(event), {n: " ".join(w.text for w in s.words) for n, s in numbered.items()},
                                    event.lang, event.honorees)
        except (ConnectorError, ValueError) as error:
            print(f"reader failed, only shared words tie knots: {error}", flush=True)
            return None
        return checked_moments(numbered, told, event.moments or [], about)

    def remove_story(self, event_id, story_id, token=None, key=None):
        with self.lock(event_id):
            event = self.owner(event_id, key) if key else self.load(event_id)
            story = self._story(event, story_id, None if key else token or "")
            if event.read_only:
                raise Problem(403, "read_only")
            event.stories.remove(story)
            old = self._forget_episode(event)
            self.save(event)
        self._drop(event_id, story.photo, old, *(t.media for t in story.takes))
        return {"ok": True, "in_box": story.id in event.archive.get("stories", [])}

    # -- organizer --------------------------------------------------------
    def desk(self, event_id, key) -> dict:
        event = self.owner(event_id, key, writing=False)
        return {**self.invitation(event_id), "episode": event.episode, "archive": event.archive,
                "speech": self.speech.name,
                "stories": [{"id": s.id, "guest": s.guest, "caption": s.caption, "photo": s.photo,
                             "approved": s.approved,
                             "takes": [{"media": t.media, "transcript": t.transcript, "duration": t.duration, "asked": t.asked}
                                       for t in s.takes]} for s in event.stories if s.takes]}

    def set_cover(self, event_id, key, cover) -> dict:
        if cover not in COVERS:
            raise Problem(400, "bad_field")
        with self.lock(event_id):
            event = self.owner(event_id, key)
            event.cover = cover
            self.save(event)
        return {"ok": True}

    def approve(self, event_id, key, story_id, approved) -> dict:
        with self.lock(event_id):
            event = self.owner(event_id, key)
            story = self._story(event, story_id)
            if not story.takes:
                raise Problem(409, "no_audio")
            story.approved = bool(approved)
            old = self._forget_episode(event)
            self.save(event)
        self._drop(event_id, old)
        return {"ok": True}

    @staticmethod
    def _forget_episode(event) -> str:
        """The episode must never keep a voice that was taken back."""
        old = event.episode.get("media", "")
        event.episode, event.moments = {}, None
        return old

    def make_episode(self, event_id, key) -> dict:
        event = self.owner(event_id, key)
        before = [(s.id, s.approved, len(s.takes)) for s in event.stories]
        if event.moments is None and self.reader:
            agreed = [s for s in event.approved() if s.compare and any(t.kind not in WEAK for t in s.takes)]
            event.moments = self._same_moments(event, agreed) if len(agreed) > 1 else []
        moments, plan = event.moments, cut_episode(event)
        if not plan["segments"]:
            raise Problem(409, "nothing_approved")
        audio, takes = silence(0.3), {}
        for segment in plan["segments"]:
            if segment["kind"] == "host":
                piece = level(read_wav(self._host_voice(segment["text"], event.lang)))
            else:
                name = segment["media"]
                if name not in takes:
                    takes[name] = read_wav(self.media(event_id, name).read_bytes())
                piece = level(cut(takes[name], segment["start"], segment["end"]))
            segment["at"], segment["seconds"] = round(seconds(audio), 2), round(seconds(piece), 2)
            audio.extend(piece)
            audio.extend(silence(0.45))
        with self.lock(event_id):
            event = self.owner(event_id, key)
            if before != [(s.id, s.approved, len(s.takes)) for s in event.stories]:
                raise Problem(409, "changed_meanwhile")
            old = self._forget_episode(event)
            event.moments = moments
            event.episode = {**plan, "media": self._keep(event_id, write_wav(audio), ".wav"),
                             "duration": round(seconds(audio), 1), "made_at": now(), "voice": self.speech.name}
            self.save(event)
        self._drop(event_id, old)
        return event.episode

    def _host_voice(self, text, lang) -> bytes:
        folder = self.root / "host"
        folder.mkdir(exist_ok=True)
        path = folder / (digest(f"{self.speech.name}|{lang}|{text}")[:32] + ".wav")
        if not path.exists():
            try:
                path.write_bytes(self.speech.speak(text, lang))
            except ConnectorError as error:
                print(f"speak failed: {error}", flush=True)
                raise Problem(502, "speech_down") from None
        return path.read_bytes()

    def archive(self, event_id, key) -> dict:
        """Copy to Box only what the organizer approved. The gateway cannot delete it later."""
        event = self.owner(event_id, key)
        if not self.can_archive(event):
            raise Problem(403, "no_box")
        if not event.approved():
            raise Problem(409, "nothing_approved")
        folder_name = lambda s: re.sub(r'[\\/:*?"<>|.]+', " ", s).strip()[:80] or "Event"
        try:
            root = self.box.folder("Forget-Me-Knot")
            folder = self.box.folder(f"{folder_name(event.title)} ({event.id})", root)
            files, listed = 0, []
            for story in event.approved():
                own = self.box.folder(f"{folder_name(story.guest)} ({story.id})", folder)
                notes = f"{story.guest}\n{story.caption}\n\n" + "\n\n".join(t.transcript for t in story.takes)
                self.box.put(own, "story.txt", notes.encode(), "text/plain; charset=utf-8")
                kept = ["story.txt"]
                if story.photo:
                    self.box.put(own, "photo.jpg", self.media(event_id, story.photo).read_bytes(), "image/jpeg")
                    kept.append("photo.jpg")
                for i, take in enumerate(story.takes, 1):
                    self.box.put(own, f"voice-{i}.wav", self.media(event_id, take.media).read_bytes(), "audio/wav")
                    kept.append(f"voice-{i}.wav")
                listed.append({"story": story.id, "files": kept})
                files += len(kept)
            if event.episode:
                self.box.put(folder, "episode.wav", self.media(event_id, event.episode["media"]).read_bytes(),
                             "audio/wav")
                listed.append({"story": "", "files": ["episode.wav"]})
                files += 1
        except ConnectorError as error:
            print(f"box failed: {error}", flush=True)
            raise Problem(502, "box_down") from None
        done = [s.id for s in event.approved()]
        with self.lock(event_id):
            event = self.load(event_id)
            event.archive = {"folder": folder, "files": files, "at": now(), "list": listed,
                             "stories": sorted({*event.archive.get("stories", []), *done})}
            self.save(event)
        return event.archive

    # -- album ------------------------------------------------------------
    def album(self, event_id) -> dict:
        event = self.load(event_id)
        names = {"": "", **{s.id: s.guest for s in event.approved()}}      # a voice taken back is not named here
        return {**self.invitation(event_id), "episode": event.episode, "in_box": event.archive.get("files", 0),
                "filed": [{"guest": names[f["story"]], "files": f["files"]} for f in event.archive.get("list", [])
                          if f["story"] in names],
                "knots": [k.to_dict() for k in find_knots(event)],
                "stories": [{"id": s.id, "guest": s.guest, "caption": s.caption, "photo": s.photo,
                             "takes": [{"media": t.media, "transcript": t.transcript, "duration": t.duration, "asked": t.asked}
                                       for t in s.takes]} for s in event.approved()]}
