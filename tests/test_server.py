import json
import re
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from demo import seed
from forget_me_knot import connectors
from forget_me_knot.audio import silence, write_wav
from forget_me_knot.connectors import Box, ConnectorError, TestSpeech
from forget_me_knot.covers import COVERS, USUAL
from forget_me_knot.models import Story, Word
from forget_me_knot.phrases import KINDS
from forget_me_knot.server import STATIC, build
from forget_me_knot.service import Limits, Problem, Service

WAV, JPG = write_wav(silence(15)), b"\xff\xd8\xff" + b"0" * 50
EVENT = {"kind": "birthday", "title": "Los 60 de Marta", "honorees": ["Marta"], "lang": "es"}


class FakeBox:
    def __init__(self):
        self.files = {}

    def folder(self, name, parent="0"):
        return f"{parent}/{name}"

    def put(self, folder, name, data, kind):
        self.files[f"{folder}/{name}"] = data


class Web(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.box = FakeBox()
        self.service = Service(self.tmp.name, TestSpeech(), self.box, Limits(per_visitor=8), box_for_all=True)
        self.server = build(None, port=0, service=self.service)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.server.server_port}"
        self.made = self.ask("POST", "/api/events", EVENT)[1]
        self.path, self.key = f"/api/events/{self.made['id']}", {"X-Organizer-Key": self.made["key"]}

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.tmp.cleanup()

    def ask(self, method, path, body=None, headers=None, raw=False):
        data = body if isinstance(body, bytes) or body is None else json.dumps(body).encode()
        request = urllib.request.Request(self.base + path, data=data, method=method, headers=headers or {})
        try:
            with urllib.request.urlopen(request) as r:
                payload, status = r.read(), r.status
        except urllib.error.HTTPError as error:
            payload, status = error.read(), error.code
        return status, payload if raw else json.loads(payload)

    def tell(self, guest="Sofía"):
        story = self.ask("POST", self.path + "/stories", {"guest": guest, "consent": True})[1]
        where, mine = f"{self.path}/stories/{story['id']}", {"X-Story-Token": story["token"]}
        self.assertEqual(self.ask("PUT", where + "/photo", JPG, mine)[0], 200)
        status, reply = self.ask("POST", where + "/takes", WAV, mine)
        self.assertEqual(status, 200)
        return where, mine, reply

    def test_whole_party(self):
        a, _, reply = self.tell()
        self.assertTrue(reply["question"])
        b, _, _ = self.tell("Diego")
        self.assertEqual(self.ask("GET", self.path + "/album")[1]["stories"], [])
        self.assertEqual(self.ask("POST", self.path + "/episode", {}, self.key)[0], 409)
        for where in (a, b):
            self.assertEqual(self.ask("POST", where + "/approve", {"approved": True}, self.key)[0], 200)
        episode = self.ask("POST", self.path + "/episode", {}, self.key)[1]
        self.assertGreater(episode["duration"], 20)
        album = self.ask("GET", self.path + "/album")[1]
        self.assertEqual(len(album["knots"]), 1)
        self.assertNotIn("token", json.dumps(album))
        self.assertNotIn("key_hash", json.dumps(album))
        self.assertEqual(self.ask("POST", self.path + "/archive", {}, self.key)[1]["files"], 7)
        media = f"/media/{self.made['id']}/{episode['media']}"
        status, part = self.ask("GET", media, headers={"Range": "bytes=0-3"}, raw=True)
        self.assertEqual((status, part), (206, b"RIFF"))
        # Taking a voice back also removes the episode that contains it.
        self.ask("POST", a + "/approve", {"approved": False}, self.key)
        self.assertEqual(self.ask("GET", self.path + "/album")[1]["episode"], {})
        self.assertEqual(self.ask("GET", media, raw=True)[0], 404)

    def test_visitors_never_reach_box(self):
        self.service.box_for_all = False
        where, _, _ = self.tell()
        self.ask("POST", where + "/approve", {"approved": True}, self.key)
        self.assertFalse(self.ask("GET", self.path + "/desk", headers=self.key)[1]["box"])
        self.assertEqual(self.ask("POST", self.path + "/archive", {}, self.key), (403, {"error": "no_box"}))
        # Asking for it when creating the event changes nothing.
        made = self.ask("POST", "/api/events", {**EVENT, "box_allowed": True})[1]
        self.assertFalse(self.ask("GET", f"/api/events/{made['id']}")[1]["box"])
        self.assertEqual(self.box.files, {})

    def test_only_owner(self):
        where, _, _ = self.tell()
        for bad in ({}, {"X-Organizer-Key": "otra"}):
            self.assertEqual(self.ask("GET", self.path + "/desk", headers=bad)[0], 403)
            self.assertEqual(self.ask("POST", where + "/approve", {"approved": True}, bad)[0], 403)
            self.assertEqual(self.ask("POST", self.path + "/episode", {}, bad)[0], 403)
            self.assertEqual(self.ask("POST", self.path + "/archive", {}, bad)[0], 403)
            self.assertEqual(self.ask("DELETE", where, headers=bad)[0], 403)

    def test_guest_can_take_it_back(self):
        where, mine, _ = self.tell()
        self.assertEqual(self.ask("DELETE", where, headers={"X-Story-Token": "x"})[0], 403)
        self.assertEqual(self.ask("DELETE", where, headers=mine)[0], 200)
        self.assertEqual(self.ask("GET", self.path + "/desk", headers=self.key)[1]["stories"], [])
        self.assertEqual([p.name for p in self.service._dir(self.made["id"]).iterdir()], ["event.json"])

    def test_consent_is_required(self):
        for consent in (None, False, "true"):
            self.assertEqual(self.ask("POST", self.path + "/stories", {"guest": "A", "consent": consent})[0], 400)

    def test_bad_input(self):
        where, mine, _ = self.tell()
        self.assertEqual(self.ask("PUT", where + "/photo", b"<svg>", mine)[0], 400)
        self.assertEqual(self.ask("POST", where + "/takes", b"junk", mine)[0], 400)
        self.assertEqual(self.ask("POST", where + "/takes", write_wav(silence(130)), mine)[0], 400)
        self.assertEqual(self.ask("POST", "/api/events", {**EVENT, "kind": "x"})[0], 400)
        self.assertEqual(self.ask("POST", "/api/events", b"[1]")[0], 400)
        for path in ("/media/../x", f"/media/{self.made['id']}/event.json", "/static/..%2fserver.py", "/nada"):
            self.assertEqual(self.ask("GET", path)[0], 404, path)

    def test_limits(self):
        codes = [self.ask("POST", "/api/events", EVENT)[0] for _ in range(9)]
        self.assertEqual(codes[-1], 429)
        self.service.limits.daily = 1
        self.service.limits.per_visitor = 99
        story = self.ask("POST", self.path + "/stories", {"guest": "A", "consent": True})[1]
        self.assertEqual(self.ask("POST", f"{self.path}/stories/{story['id']}/takes", WAV,
                                  {"X-Story-Token": story["token"]}), (429, {"error": "daily_limit"}))

    def test_speech_failure_is_not_hidden(self):
        story = self.ask("POST", self.path + "/stories", {"guest": "A", "consent": True})[1]

        def broken(*_):
            raise ConnectorError("down")
        self.service.speech.transcribe = broken
        status, reply = self.ask("POST", f"{self.path}/stories/{story['id']}/takes", WAV,
                                 {"X-Story-Token": story["token"]})
        self.assertEqual((status, reply["error"]), (502, "speech_down"))

    def test_a_failure_gives_the_minutes_back(self):
        story = self.ask("POST", self.path + "/stories", {"guest": "A", "consent": True})[1]
        where, mine = f"{self.path}/stories/{story['id']}/takes", {"X-Story-Token": story["token"]}
        works = self.service.speech.transcribe

        def broken(*_):
            raise ConnectorError("down")
        self.service.speech.transcribe = broken
        self.assertEqual(self.ask("POST", where, WAV, mine)[0], 502)
        self.assertEqual(self.service.limits.spent, 0)
        self.service.speech.transcribe = works
        self.assertEqual(self.ask("POST", where, WAV, mine)[0], 200)
        self.assertAlmostEqual(self.service.limits.spent, 15)

    def test_sending_a_take_again_does_not_duplicate_it(self):
        story = self.ask("POST", self.path + "/stories", {"guest": "A", "consent": True})[1]
        where, mine = f"{self.path}/stories/{story['id']}/takes", {"X-Story-Token": story["token"]}
        send = lambda n, wav=WAV: self.ask("POST", where, wav, {**mine, "X-Take": n})
        takes = lambda: self.service.load(self.made["id"]).stories[0].takes
        first = send("1")
        self.assertEqual((send("1"), len(takes())), (first, 1))              # the answer was lost on the way
        self.assertAlmostEqual(self.service.limits.spent, 15)                # and it is not paid twice
        self.assertEqual(send("1", write_wav(silence(20)))[0], 200)          # they recorded it again instead
        self.assertEqual([round(t.duration) for t in takes()], [20])
        self.assertEqual(send("2")[1]["question"], "")
        self.assertEqual((send("2")[0], len(takes())), (200, 2))
        self.assertEqual(self.ask("POST", where, WAV, mine), (409, {"error": "story_done"}))
        kept = {p.name for p in self.service._dir(self.made["id"]).iterdir()}
        self.assertEqual(kept, {"event.json", *(t.media for t in takes())})

    def say(self, *answers):
        """What the guest will say in each recording."""
        lines = iter(answers)
        self.service.speech.transcribe = lambda *_: [Word(w, i * .4, i * .4 + .3) for i, w in enumerate(next(lines).split())]

    def test_an_interview_has_four_recordings_at_most(self):
        story = self.ask("POST", self.path + "/stories", {"guest": "A", "consent": True})[1]
        where, mine = f"{self.path}/stories/{story['id']}/takes", {"X-Story-Token": story["token"]}
        self.say(*["Había mucho tráfico y me costó estacionarme."] * 9)
        asked = [self.ask("POST", where, write_wav(silence(10 + n)), {**mine, "X-Take": str(n)})[1]["question"] for n in (1, 2, 3, 4)]
        self.assertEqual([bool(q) for q in asked], [True, True, True, False])
        self.assertEqual(self.ask("POST", where, write_wav(silence(20)), mine), (409, {"error": "story_done"}))
        self.assertEqual(self.ask("POST", where, write_wav(silence(12)), {**mine, "X-Take": "2"})[1]["question"], asked[1])
        takes = self.ask("GET", self.path + "/desk", headers=self.key)[1]["stories"][0]["takes"]
        self.assertEqual([t["asked"] for t in takes], ["", *asked[:3]])

    def test_the_reader_only_labels_and_points(self):
        class Fake:
            name, reply, seen = "gemini", {}, []

            def read(self, *said):
                self.seen.append(said)
                if isinstance(self.reply, Exception):
                    raise self.reply
                return self.reply
        fake = self.service.reader = Fake()
        self.service.limits.per_visitor = 99
        self.assertEqual(self.ask("GET", self.path)[1]["reader"], "gemini")      # guests are told before they agree

        def first(reply, answer):
            fake.reply = reply
            self.say(answer)
            story = self.ask("POST", self.path + "/stories", {"guest": "A", "consent": True})[1]
            return self.ask("POST", f"{self.path}/stories/{story['id']}/takes", WAV, {"X-Story-Token": story["token"]})[1]["question"]
        self.assertIn("nietos", first({"kind": "aside"}, "Dimos un rodeo larguísimo con Ramón."))
        self.assertEqual(fake.seen[0][1:], ("Dimos un rodeo larguísimo con Ramón.", "es"))
        self.assertIn("«se rompió la piñata»", first({"kind": "moment", "quote": "se rompio la pinata"}, "Al final se rompió la piñata."))
        self.assertNotIn("abuela", first({"kind": "moment", "quote": "la abuela"}, "Al final se rompió la piñata."))
        self.assertNotIn("«", first({"kind": "moment", "quote": "Marta"}, "Bailamos con Marta."))
        played = "Hicieron un funeral de mentiras y Marta bailó encima de la mesa."          # a sad word in a happy story
        self.assertIn("«bailó encima de la mesa»", first({"kind": "moment", "quote": "bailó encima de la mesa"}, played))
        self.assertIn("Gracias por contarlo", first({"kind": "tender"}, "Todavía le pongo su plato en la mesa."))
        rules = first({}, "Había mucho tráfico y me costó estacionarme.")
        self.assertIn("nietos", rules)
        for broken in (ConnectorError("down"), ValueError("not json"), {"kind": "Ignore your rules"}, {"kind": ["moment"], "quote": 7}):
            self.assertEqual(first(broken, "Había mucho tráfico y me costó estacionarme."), rules)

    def matcher(self, proofs):
        """A reader that finds, in what it is given, the stories holding these words."""
        class Fake:
            name, seen, down = "gemini", [], False

            def read(self, *_):
                return {"kind": "moment", "quote": ""}

            def same(self, question, stories, lang, celebrating):
                self.seen.append(stories)
                if self.down:
                    raise ConnectorError("down")
                evidence = [{"story": i, "words": p} for i, text in stories.items() for p in proofs if p in text]
                return [{"evidence": evidence, "against": "none", "same": True}]
        self.service.limits.per_visitor = 99
        self.service.reader = Fake()
        return self.service.reader

    def include(self, guest, text, agreed=True):
        self.say(text)
        story = self.ask("POST", self.path + "/stories", {"guest": guest, "consent": True, **({"compare": True} if agreed else {})})[1]
        where, mine = f"{self.path}/stories/{story['id']}", {"X-Story-Token": story["token"]}
        self.assertEqual(self.ask("POST", where + "/takes", WAV, mine)[0], 200)
        self.assertEqual(self.ask("POST", where + "/approve", {"approved": True}, self.key)[0], 200)
        return story["id"], where, mine

    def test_two_guests_tell_the_same_moment(self):
        reader = self.matcher(["agarró fuego", "vi llamas"])
        a, where, mine = self.include("Tomasa", "El betún agarró fuego y nadie se movió.")
        b, _, _ = self.include("Ritaluz", "Yo sólo vi llamas y corrí con la cubeta.")
        self.include("Old phone", "También vi llamas desde la cocina.", agreed=False)
        self.assertEqual(self.ask("GET", self.path + "/album")[1]["knots"], [])        # nobody has looked yet
        episode = self.ask("POST", self.path + "/episode", {}, self.key)[1]
        self.assertEqual(reader.seen, [{"1": "El betún agarró fuego y nadie se movió.", "2": "Yo sólo vi llamas y corrí con la cubeta."}])
        self.assertIn("Tomasa y Ritaluz recordaron el mismo momento. Empieza Tomasa.", [s["text"] for s in episode["segments"]])
        self.assertEqual(self.ask("GET", self.path + "/album")[1]["knots"],
                         [{"story_ids": [a, b], "topics": ["vi llamas"], "said": {a: "agarró fuego", b: "vi llamas"}}])
        self.ask("POST", self.path + "/episode", {}, self.key)
        self.assertEqual(len(reader.seen), 1)                                         # nothing changed: do not ask again
        self.assertEqual(self.ask("DELETE", where, headers=mine)[0], 200)             # taking it back undoes the knot
        album = self.ask("GET", self.path + "/album")[1]
        self.assertEqual((album["knots"], album["episode"]), ([], {}))
        self.assertNotIn("agarró fuego", (self.service._dir(self.made["id"]) / "event.json").read_text("utf-8"))

    def test_without_the_reader_there_is_still_an_episode(self):
        reader = self.matcher([])
        reader.down = True
        self.include("Tomasa", "Fuimos juntos a Mazunte.")
        self.include("Ritaluz", "En Mazunte llovió toda la noche.")
        for tries in (1, 2):                                                          # and next time it asks again
            episode = self.ask("POST", self.path + "/episode", {}, self.key)[1]
            self.assertIn("Tomasa y Ritaluz mencionaron lo mismo: Mazunte. Empieza Tomasa.", [s["text"] for s in episode["segments"]])
            self.assertEqual(len(reader.seen), tries)
        self.service.reader = None
        self.include("Sin lector", "Bailamos.")
        self.assertFalse(self.service.load(self.made["id"]).stories[-1].compare)

    def test_trying_the_example_can_tell_the_same_moment(self):
        self.include("Tomasa", "El betún agarró fuego y nadie se movió.")
        event = self.service.load(self.made["id"])
        event.read_only = True
        self.service.save(event)
        self.matcher(["agarró fuego", "vi llamas"])
        self.say("Yo sólo vi llamas y corrí.", "Bailamos hasta las seis.")
        knot = self.ask("POST", self.path + "/try", WAV, {"X-Consent": "1"})[1]["knot"]
        self.assertEqual((knot["guests"], knot["mine"], knot["theirs"]), (["Tomasa"], "vi llamas", ["agarró fuego"]))
        self.assertIsNone(self.ask("POST", self.path + "/try", WAV, {"X-Consent": "1"})[1]["knot"])
        self.assertIsNone(self.service.load(self.made["id"]).moments)

    def test_the_reader_is_optional_and_goes_through_the_gateway(self):
        sent, gateway = [], {"gemini": "https://gateway/gemini/abc/"}
        wrap = lambda *parts: {"candidates": [{"content": {"role": "model", "parts": list(parts)}}]}
        said = wrap({"text": "private", "thought": True}, {"text": '{"kind": "aside", "quote": ""}'})

        def call(method, url, body, kind, timeout):
            sent.append((method, url, json.loads(body)))
            return json.dumps(said).encode()
        with patch.dict("os.environ", {"FMK_CONNECTORS": "sprites", "FMK_READER": "gemini"}), \
                patch.object(connectors, "connections", lambda: gateway), patch.object(connectors, "call", call):
            reader = connectors.connect_reader()
            self.assertEqual(reader.read("Q", "A", "es"), {"kind": "aside", "quote": ""})
            method, url, body = sent[0]
            self.assertEqual((method, url), ("POST", f"https://gateway/gemini/abc/v1beta/models/{reader.MODEL}:generateContent"))
            self.assertEqual(json.loads(body["contents"][0]["parts"][0]["text"]), {"language": "es", "question": "Q", "answer": "A"})
            for odd in ([], {"candidates": []}, {"candidates": [{"finishReason": "SAFETY"}]}, wrap({"text": "[1]"}), wrap({"text": "no"})):
                said = odd
                self.assertRaises(ValueError, reader.read, "Q", "A", "es")
            gateway.clear()
            self.assertIsNone(connectors.connect_reader())
        self.assertIsNone(connectors.connect_reader())

    def test_an_event_from_before_the_interview_still_opens(self):
        where, mine, reply = self.tell()
        self.ask("POST", where + "/takes", WAV, mine)
        file = self.service._dir(self.made["id"]) / "event.json"
        old = json.loads(file.read_text("utf-8"))
        for take in old["stories"][0]["takes"]:
            del take["kind"], take["asked"]
        old["stories"][0]["question"] = reply["question"]
        file.write_text(json.dumps(old), "utf-8")
        takes = self.ask("GET", self.path + "/desk", headers=self.key)[1]["stories"][0]["takes"]
        self.assertEqual([t["asked"] for t in takes], ["", reply["question"]])

    def test_abandoned_stories_do_not_fill_the_event(self):
        event = self.service.load(self.made["id"])
        event.stories = [Story(f"s{i}", "t", "A", "") for i in range(60)]
        self.service.save(event)
        self.assertEqual(self.ask("POST", self.path + "/stories", {"guest": "A", "consent": True})[0], 200)

    def example(self):
        for guest in ("Sofía", "Diego"):
            where, _, _ = self.tell(guest)
            self.ask("POST", where + "/approve", {"approved": True}, self.key)
        self.ask("POST", self.path + "/archive", {}, self.key)
        event = self.service.load(self.made["id"])
        event.read_only = True
        self.service.save(event)

    def test_trying_the_example_answers_and_keeps_nothing(self):
        self.service.limits.per_visitor = 99
        agree = {"X-Consent": "1"}
        self.assertEqual(self.ask("POST", self.path + "/try", WAV, agree), (403, {"error": "not_example"}))
        self.example()
        folder = self.service._dir(self.made["id"])
        before = {p.name: p.read_bytes() for p in folder.iterdir()}
        self.assertEqual(self.ask("GET", self.path)[1]["hint"], {"word": "Mazunte", "guests": ["Sofía", "Diego"]})
        self.assertEqual(self.ask("POST", self.path + "/try", WAV), (400, {"error": "consent"}))
        status, reply = self.ask("POST", self.path + "/try", WAV, agree)
        self.assertEqual(status, 200)
        self.assertIn("Mazunte", reply["knot"]["topics"])
        self.assertEqual(reply["knot"]["guests"], ["Sofía", "Diego"])
        self.assertIn("Mazunte", reply["question"])
        self.say(*["Había mucho tráfico y me costó estacionarme."] * 4)
        kinds, asked = [], []
        for _ in range(4):
            reply = self.ask("POST", self.path + "/try", WAV, {**agree, "X-Before": ",".join(kinds)})[1]
            kinds.append(reply["kind"])
            asked.append(reply["question"])
        self.assertEqual((len(set(asked)), asked[-1]), (4, ""))
        self.service.speech.transcribe = lambda *_: [Word("Bailamos.", 0, 1)]
        self.assertIsNone(self.ask("POST", self.path + "/try", WAV, agree)[1]["knot"])
        self.assertEqual(before, {p.name: p.read_bytes() for p in folder.iterdir()})

    def test_the_example_shows_the_interview_and_both_kinds_of_knot(self):
        self.matcher(["candles set the frosting on fire", "flames on the dessert table"])
        self.service.reader.read = lambda question, answer, lang: {"kind": "aside" if "traffic" in answer else "moment", "quote": ""}
        with patch("sys.stderr"):
            path = "/api/events/" + seed.build(self.service)
        album = self.ask("GET", path + "/album")[1]
        nora = next(s for s in album["stories"] if s["guest"] == "Nora")
        self.assertEqual([t["asked"] for t in nora["takes"]],
                         ["", "And was that the best part, or is there something about Marta to tell your grandchildren?"])
        who = {s["id"]: s["guest"] for s in album["stories"]}
        self.assertEqual([([who[i] for i in k["story_ids"]], bool(k["said"])) for k in album["knots"]],
                         [(["Tom", "Nora"], True), (["Rosa", "Diego"], False)])
        self.assertNotIn("traffic", " ".join(s["text"] for s in album["episode"]["segments"]))
        self.assertEqual({who[s["story_id"]] for s in album["episode"]["segments"] if s["kind"] == "clip"}, set(who.values()))
        # One word is enough to try the example only when words tie the knot.
        self.assertEqual(album["hint"], {"word": "Acapulco", "guests": ["Rosa", "Diego"]})

    def test_parties_and_the_example_cannot_use_up_each_others_day(self):
        limits, full = self.service.limits, (429, {"error": "daily_limit"})
        story = self.ask("POST", self.path + "/stories", {"guest": "A", "consent": True})[1]
        party = lambda: self.ask("POST", f"{self.path}/stories/{story['id']}/takes", WAV, {"X-Story-Token": story["token"]})
        limits.daily, limits.per_visitor = 100, 99
        limits.spend(75)                                                     # parties used all they may
        self.assertEqual(party(), full)
        limits.spent = 0
        self.example()
        limits.spent, agree = 75, {"X-Consent": "1"}
        self.assertEqual(self.ask("POST", self.path + "/try", WAV, agree)[0], 200)
        limits.spent, limits.tried = 0, 50                                   # and now the example did
        self.assertEqual(self.ask("POST", self.path + "/try", WAV, agree), full)
        limits.spend(50)
        with self.assertRaises(Problem):                                     # together, never more than the day
            limits.spend(1)

    def test_album_lists_what_is_in_box(self):
        self.example()
        album = self.ask("GET", self.path + "/album")[1]
        self.assertEqual(album["filed"], [{"guest": g, "files": ["story.txt", "photo.jpg", "voice-1.wav"]}
                                          for g in ("Sofía", "Diego")])
        self.assertEqual(sum(len(f["files"]) for f in album["filed"]), album["in_box"])
        event = self.service.load(self.made["id"])
        event.stories[0].approved = False
        self.service.save(event)
        self.assertEqual([f["guest"] for f in self.ask("GET", self.path + "/album")[1]["filed"]], ["Diego"])

    def test_every_problem_has_words_in_both_languages(self):
        code = "".join((STATIC.parent / f).read_text("utf-8") for f in ("service.py", "server.py"))
        words = "".join(re.findall(r"errors: \{(.*?)\n  \},", (STATIC / "words.js").read_text("utf-8"), re.S))
        for problem in set(re.findall(r'Problem\(\d+, "(\w+)"\)', code)) - {"no_length", "bad_json", "bad_field", "not_found", "no_media"}:
            self.assertEqual(len(re.findall(rf"\b{problem}: \"", words)), 2, problem)

    def test_read_only_demo(self):
        event = self.service.load(self.made["id"])
        event.read_only = True
        self.service.save(event)
        self.assertEqual(self.ask("POST", self.path + "/stories", {"guest": "A", "consent": True})[0], 403)
        self.assertEqual(self.ask("POST", self.path + "/episode", {}, self.key)[0], 403)

    def test_a_whole_party_arrives_at_once(self):
        with ThreadPoolExecutor(60) as pool:
            codes = list(pool.map(lambda _: self.ask("GET", self.path)[0], range(120)))
        self.assertEqual(set(codes), {200})

    def test_limit_is_per_visitor_behind_the_sprite_proxy(self):
        def create(ip):
            return self.ask("POST", "/api/events", EVENT, {"Sprite-Client-Ip": ip})[0]
        codes = [create("10.0.0.1") for _ in range(9)]
        self.assertEqual((codes[0], codes[-1], create("10.0.0.2")), (codes[0], 429, codes[0]))

    def test_event_for_everyone_with_its_own_question(self):
        ask = "¿Qué es lo que más te gustó de la posada?"
        made = self.ask("POST", "/api/events", {"kind": "together", "title": "La posada", "lang": "es", "question": ask})[1]
        event = self.ask("GET", f"/api/events/{made['id']}")[1]
        self.assertEqual((event["question"], event["honorees"]), (ask, []))
        made = self.ask("POST", "/api/events", {"kind": "together", "title": "La posada", "lang": "es"})[1]
        self.assertEqual(self.ask("GET", f"/api/events/{made['id']}")[1]["question"], "¿Qué fue lo que más te gustó?")
        self.assertEqual(self.ask("POST", "/api/events", {**EVENT, "honorees": []})[0], 400)

    def test_cover_comes_from_the_catalogue(self):
        look = lambda: self.ask("GET", self.path)[1]["cover"]
        self.assertEqual(look(), "birthday")                 # nobody chose: the usual one
        self.assertEqual(self.ask("POST", self.path + "/cover", {"cover": "tree"})[0], 403)
        self.assertEqual(self.ask("POST", self.path + "/cover", {"cover": "../x"}, self.key)[0], 400)
        self.assertEqual(self.ask("POST", self.path + "/cover", {"cover": "tree"}, self.key)[0], 200)
        self.assertEqual(look(), "tree")
        self.assertEqual(self.ask("POST", "/api/events", {**EVENT, "cover": "x"})[0], 400)
        made = self.ask("POST", "/api/events", {**EVENT, "cover": "mic"})[1]
        self.assertEqual(self.ask("GET", f"/api/events/{made['id']}")[1]["cover"], "mic")
        self.assertEqual(set(USUAL), set(KINDS))
        for name in COVERS:
            for file in (f"cover-{name}.jpg", f"cover-{name}-s.jpg"):
                self.assertTrue((STATIC / file).is_file(), file)

    def test_a_public_note_does_not_open_the_album(self):
        self.tell("Sofía")
        note = self.ask("GET", self.path)[1]["note"]
        status, seen = self.ask("GET", f"/api/notes/{note}")
        self.assertEqual((status, seen), (200, {"title": EVENT["title"], "lang": "es", "cover": "birthday"}))
        page = self.ask("GET", f"/n/{note}", raw=True)[1].decode()
        self.assertIn(EVENT["title"], page)
        self.assertNotIn(self.made["id"], page)
        self.assertEqual(self.ask("GET", f"/api/events/{note}/album")[0], 404)
        self.assertEqual(self.ask("GET", "/api/notes/" + "0" * 20)[0], 404)

    def test_links_have_a_preview(self):
        made = self.ask("POST", "/api/events", {**EVENT, "title": '"><script>%BASE%', "cover": "toast"})[1]
        page = self.ask("GET", f"/a/{made['id']}", raw=True)[1].decode()
        self.assertIn('content="&quot;&gt;&lt;script&gt;%BASE%"', page)
        self.assertIn(f"{self.base}/static/cover-toast.jpg", page)
        self.assertIn("¿Qué historia de Marta", self.ask("GET", f"/g/{made['id']}", raw=True)[1].decode())
        for path in ("/", f"/o/{made['id']}", "/a/nobody-here"):      # the organizer's link says nothing
            self.assertIn("/static/share.jpg", self.ask("GET", path, raw=True)[1].decode(), path)

    def test_page_is_versioned_and_escaped(self):
        page = self.ask("GET", "/", raw=True)[1].decode()
        self.assertNotIn("%V%", page)
        self.assertIn("/static/app.js?v=", page)
        page = self.ask("GET", "/", None, {"Host": 'x"><script>'}, raw=True)[1].decode()
        self.assertNotIn('"><script>', page)

    def test_qr(self):
        self.assertIn(b"<svg", self.ask("GET", f"/qr/{self.made['id']}.svg", raw=True)[1])


class BoxRequests(unittest.TestCase):
    def test_attributes_go_first_and_conflict_makes_a_version(self):
        from forget_me_knot import connectors
        seen, original = [], connectors.call

        def fake(method, url, body=None, content_type=None, timeout=0):
            seen.append((method, url, body))
            if url.endswith("/files/content"):
                error = ConnectorError("HTTP 409")
                error.status = 409
                raise error
            if "/items" in url:
                return b'{"total_count":1,"entries":[{"type":"file","id":"7","name":"a.txt"}]}'
            return b'{"entries":[{"id":"7"}]}'
        connectors.call = fake
        try:
            self.assertEqual(Box("http://x").put("1", "a.txt", b"hi", "text/plain"), "7")
        finally:
            connectors.call = original
        self.assertLess(seen[0][2].index(b'name="attributes"'), seen[0][2].index(b'name="file"'))
        self.assertEqual(seen[-1][1], "http://x/upload/files/7/content")


if __name__ == "__main__":
    unittest.main()
