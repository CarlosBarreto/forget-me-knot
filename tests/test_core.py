import unittest

from forget_me_knot.audio import RATE, cut, level, read_wav, seconds, silence, write_wav
from forget_me_knot.editor import cut_episode, sentences
from forget_me_knot.interview import MAX_TAKES, next_question, read_answer
from forget_me_knot.knots import checked_moments, find_knots, loose_threads
from forget_me_knot.models import Event, Story, Take, Word
from forget_me_knot.phrases import join_names, opening_question
from forget_me_knot.text import own_words, same_word, stem


def story(sid, guest, text, approved=True, pace=0.4):
    words = [Word(w, i * pace, (i + 0.9) * pace) for i, w in enumerate(text.split())]
    return Story(sid, "t" * 24, guest, "2026-12-29", takes=[Take(sid + ".wav", len(words) * pace, words)],
                 approved=approved)


def event(*stories, lang="es", honorees=("Ana", "Luis"), kind="wedding"):
    return Event("evento1", "x", kind, "La boda de Ana y Luis", list(honorees), lang, "2026-12-29",
                 stories=list(stories))


TRIP_A = "Fuimos todos a la playa de Mazunte en camión. Ana olvidó las maletas y nos dio un ataque de risa."
TRIP_B = "Yo manejaba de noche. Cuando por fin llegamos a Mazunte llovía muchísimo y Luis cantaba."
DANCE = "En la prepa bailaban danzón. El maestro Ernesto les puso diez y casi lloran."


CAKE_A = "La abuela sopló las velas y el betún agarró fuego. Nadie se movió. Dijo que era de chocolate ahumado."
CAKE_B = "Yo sólo vi llamas en la mesa. Llegué corriendo con la cubeta y ella ya estaba partiendo rebanadas."


class SameMoment(unittest.TestCase):
    def claim(self, *proofs, same=True):
        return [{"evidence": [{"story": s, "words": w} for s, w in proofs], "against": "none", "same": same}]

    def setUp(self):
        self.a, self.b, self.c = story("a", "Tom", CAKE_A), story("b", "Rita", CAKE_B), story("c", "Elena", DANCE)
        self.seen = {"1": self.a, "2": self.b, "3": self.c}

    def test_a_claim_needs_words_each_guest_said(self):
        good = self.claim(("1", "el betun agarro fuego"), ("2", "vi llamas en la mesa"))
        self.assertEqual(checked_moments(self.seen, good), [{"a": "el betún agarró fuego", "b": "vi llamas en la mesa"}])
        for bad in (self.claim(("1", "el betún agarró fuego"), ("2", "se quemó el pastel")), self.claim(("1", "el betún agarró fuego")),
                    self.claim(("1", "el betún agarró fuego"), ("1", "Nadie se movió")), self.claim(("1", "fuego"), ("2", "llamas")),
                    self.claim(("1", "el betún agarró fuego"), ("9", "vi llamas en la mesa")),
                    self.claim(("1", "el betún agarró fuego"), ("2", "vi llamas en la mesa"), same=False),
                    None, {}, "x", [None], [{"same": True}], [{"same": True, "evidence": [None, 7, {"story": "1", "words": 5}]}]):
            self.assertEqual(checked_moments(self.seen, bad), [], bad)

    def test_a_story_belongs_to_one_moment(self):
        twice = self.claim(("1", "el betún agarró fuego"), ("2", "vi llamas en la mesa")) + self.claim(
            ("2", "partiendo rebanadas"), ("3", "bailaban danzón"))
        self.assertEqual(len(checked_moments(self.seen, twice)), 1)

    def test_three_guests_can_share_one_moment(self):
        fire, flames, dance = ("1", "el betún agarró fuego"), ("2", "vi llamas en la mesa"), ("3", "bailaban danzón")
        pairs = lambda *some: [claim for pair in some for claim in self.claim(*pair)]
        together = [{"a": "el betún agarró fuego", "b": "vi llamas en la mesa", "c": "bailaban danzón"}]
        self.assertEqual(checked_moments(self.seen, self.claim(fire, flames, dance)), together)
        self.assertEqual(checked_moments(self.seen, pairs((fire, flames), (fire, dance), (flames, dance))), together)
        # 1 with 2 and 2 with 3 does not say that 1 goes with 3.
        self.assertEqual([set(m) for m in checked_moments(self.seen, pairs((fire, flames), (flames, dance)))], [{"a", "b"}])
        self.assertEqual([set(m) for m in checked_moments(self.seen, pairs((fire, flames), (flames, dance)), about="c")], [{"b", "c"}])
        # What was proved before still counts.
        known = [{"a": "el betún agarró fuego", "b": "vi llamas en la mesa"}]
        self.assertEqual([set(m) for m in checked_moments(self.seen, pairs((fire, dance), (flames, dance)), known, "c")], [{"a", "b", "c"}])

    def test_each_knot_is_called_what_it_is(self):
        e = event(self.a, self.b, story("d", "Sofía", TRIP_A), story("f", "Diego", TRIP_B))
        self.assertEqual([k.story_ids for k in find_knots(e)], [["d", "f"]])          # no shared words about the cake
        e.moments = [{"a": "el betún agarró fuego", "b": "vi llamas en la mesa"}]
        cake, trip = find_knots(e)
        self.assertEqual((cake.story_ids, cake.topics, trip.topics[0], trip.said),
                         (["a", "b"], ["vi llamas en la mesa"], "Mazunte", {}))
        plan = cut_episode(e)
        lines = [s["text"] for s in plan["segments"] if s["kind"] == "host"]
        self.assertIn("Tom y Rita recordaron el mismo momento. Empieza Tom.", lines)
        self.assertIn("Sofía y Diego mencionaron lo mismo: Mazunte. Empieza Sofía.", lines)
        clips = {s["story_id"]: s for s in plan["segments"] if s["kind"] == "clip"}
        self.assertEqual((clips["a"]["reason"], clips["b"]["reason"]), ("moment:el betún agarró fuego", "moment:vi llamas en la mesa"))
        self.assertIn("llamas", clips["b"]["text"])
        e.stories.remove(self.b)                                                      # one voice is not a knot
        self.assertEqual([k.story_ids for k in find_knots(e)], [["d", "f"]])


class Knots(unittest.TestCase):
    def test_same_place_ties_two_stories(self):
        knots = find_knots(event(story("a", "Sofía", TRIP_A), story("b", "Diego", TRIP_B), story("c", "Elena", DANCE)))
        self.assertEqual([k.story_ids for k in knots], [["a", "b"]])
        self.assertEqual(knots[0].topics[0], "Mazunte")

    def test_honorees_and_guests_never_tie(self):
        e = event(story("a", "Sofía", "Una tarde Ana llamó a Diego por teléfono."),
                  story("b", "Diego", "Recuerdo que con Ana y Sofía comimos tacos."))
        self.assertEqual(find_knots(e), [])

    def test_misheard_name_still_ties(self):
        e = event(story("a", "Sofía", "Llegamos juntos a Mazunte."), story("b", "Diego", "Nos perdimos en Masunte."))
        self.assertEqual(len(find_knots(e)), 1)

    def test_third_story_needs_the_same_words(self):
        e = event(story("a", "Sofía", "Llegamos juntos a Mazunte."),
                  story("b", "Diego", "Salimos de Mazunte hacia Oaxaca."),
                  story("c", "Elena", "Comimos mole en Oaxaca."))
        knots = find_knots(e)
        self.assertEqual(sum(len(k.story_ids) for k in knots), 2)

    def test_three_voices_one_moment(self):
        e = event(*(story(i, i * 3, f"Aquella tarde en Mazunte pasó algo {w}.") for i, w in
                    (("x", "raro"), ("y", "lindo"), ("z", "tremendo"))))
        self.assertEqual([len(k.story_ids) for k in find_knots(e)], [3])

    def test_unapproved_story_stays_private(self):
        e = event(story("a", "Sofía", TRIP_A, approved=False), story("b", "Diego", TRIP_B))
        self.assertEqual(find_knots(e), [])
        self.assertNotIn("Sofía", [t["guest"] for t in loose_threads(e)])

    def test_loose_thread_and_follow_up(self):
        e = event(story("a", "Sofía", TRIP_A))
        self.assertEqual(loose_threads(e), [{"word": "Mazunte", "guest": "Sofía"}])
        self.assertIn("¿quién más", next_question(e, e.stories[0]))
        long = story("b", "Diego", TRIP_B + " " + TRIP_B + " " + TRIP_B)
        self.assertIn("Mazunte", next_question(e, long))


class Everyone(unittest.TestCase):
    def test_plural_of_an_e_word_is_the_same_word(self):
        self.assertTrue(same_word(stem("golpes"), stem("golpe")))
        self.assertFalse(same_word("casa", "caso"))

    def test_event_about_nobody_asks_about_the_others(self):
        party = event(lang="es", honorees=(), kind="together")
        self.assertEqual(opening_question(party), "¿Qué fue lo que más te gustó?")
        self.assertNotIn("{", next_question(party, story("s1", "Lupita", "lo mejor fue la escoba que se rompió " * 5)))


PARKING = {"es": "Al llegar había mucho tráfico y me costó estacionarme.", "en": "There was so much traffic and I could not find parking."}
PRAISE = {"es": "Todo estuvo muy bonito, muchas felicidades.", "en": "Everything was beautiful, congratulations."}


class Interview(unittest.TestCase):
    def talk(self, *answers, lang="es", honorees=(), kind="together", pace=0.4):
        """The questions a guest gets after each answer."""
        party, asked = event(lang=lang, honorees=honorees, kind=kind), []
        guest = story("a", "Lupita", answers[0], pace=pace)
        takes, guest.takes = [story("a", "Lupita", a, pace=pace).takes[0] for a in answers], []
        for take in takes:
            take.kind = read_answer(party, take.words)
            guest.takes.append(take)
            asked.append(next_question(party, guest))
        return asked, guest

    def test_a_happy_story_is_not_a_tragedy(self):
        happy = {"en": ["Marta lost her sandal in the sea and danced barefoot all night.", "She lost her mind when she saw the piñata.",
                        "That party was sick, we danced all night.", "I miss her cooking, she made mole for everyone.",
                        "We met by accident at the bus stop.", "The music died and Marta started singing.",
                        "I almost had a heart attack when she jumped out of the cake.", "We lost the game, but we still talk about the cake.",
                        "We lost my dad at the airport and found him singing."],
                 "es": ["Perdimos a mi primo en la pista y apareció bailando.", "Nos conocimos por accidente en la fila.",
                        "Mi tía trabaja en el hospital y llegó en uniforme a la fiesta.", "Mi hija ya no está chiquita y bailó el vals conmigo.",
                        "Casi me da un infarto cuando salió del pastel.", "Marta nos dejó bailar en la mesa."]}
        hurts = {"en": ["We lost my grandfather in March.", "My mom died last year.", "He had a stroke and Marta stayed.",
                        "I miss him every day.", "She lost her husband and still came.", "My brother is no longer with us."],
                 "es": ["Mi abuelo falleció en marzo.", "Perdimos a mi abuela el año pasado.", "Le dio un infarto y Marta se quedó con él.",
                        "Cuando me hospitalizaron, Marta fue diario.", "Perdió a su esposo y aun así vino.", "Mi hermano ya no está con nosotros."]}
        for said, tender in ((happy, False), (hurts, True)):
            for lang, texts in said.items():
                for text in texts:
                    with self.subTest(text):
                        words = story("a", "Lupita", text).takes[0].words
                        self.assertEqual(read_answer(event(lang=lang), words) == "tender", tender)

    def test_the_traffic_is_not_the_story(self):
        asked, guest = self.talk(PARKING["es"], "Bailé con mi mamá y nos ganó la risa. " * 5)
        self.assertEqual(asked[0], "¿Y eso fue lo más emocionante, o hay algo del evento que les quieras contar a tus nietos?")
        self.assertTrue(asked[1])                                        # now there is a moment: one more detail
        self.assertEqual([t.kind for t in guest.takes], ["aside", "moment"])
        self.assertEqual(guest.told, guest.takes[1:])
        about = self.talk(PARKING["en"], lang="en", honorees=("Marta",), kind="birthday")[0]
        self.assertIn("something about Marta to tell your grandchildren", about[0])

    def test_it_never_asks_for_ever_nor_the_same_thing(self):
        for lang in ("es", "en"):
            for answers in ([PARKING[lang]] * 9, [PRAISE[lang]] * 9, [PARKING[lang], PRAISE[lang]] * 5):
                asked, _ = self.talk(*answers[:MAX_TAKES], lang=lang)
                self.assertEqual((len(asked), asked[-1]), (4, ""), answers[0])
                self.assertEqual(len(set(asked[:3])), 3)
                self.assertTrue(all(asked[:3]) and "{" not in "".join(asked))

    def test_one_more_question_is_enough_for_a_good_story(self):
        self.assertEqual(self.talk("Bailé con mi mamá y nos ganó la risa.", "Se quitó los zapatos y siguió.")[0][1], "")
        self.assertEqual(self.talk("Bailé con mi mamá y nos ganó la risa.", PARKING["es"])[0][1], "")
        self.assertEqual(self.talk(PRAISE["es"], "Eso es todo.", "Nada más, gracias.")[0][2], "")

    def test_something_painful_is_asked_once_and_gently(self):
        asked, _ = self.talk("Mi abuelo murió en marzo y a él le encantaban las posadas.", "Que se le quería mucho, ya murió.")
        self.assertEqual(asked, ["Gracias por contarlo. ¿Qué te gustaría que recordáramos?", ""])
        self.assertNotIn("Gracias por contarlo", self.talk("Me estaba muriendo de risa con mi primo.")[0][0])

    def test_a_street_in_a_complaint_is_not_a_moment(self):
        self.assertIn("nietos", self.talk("Había un tráfico horrible en Periférico y di mil vueltas para estacionarme.")[0][0])

    def test_quotes_are_only_what_was_said(self):
        words = story("a", "Lupita", "Luego Ramón rompió la piñata, con la escoba.").takes[0].words
        self.assertEqual(own_words(words, "rompio la PIÑATA"), "rompió la piñata")
        toast = story("b", "Lupita", "Then her sister's toast, “wow”.").takes[0].words
        self.assertEqual(own_words(toast, "Her sister's toast"), "her sister's toast")
        for invented in ("la abuela", "", "rompió piñata", "{who}", "Luego Ramón rompió la piñata con la escoba"):
            self.assertEqual(own_words(words, invented), "")

    def test_the_episode_leaves_the_traffic_out(self):
        _, guest = self.talk(PARKING["es"], TRIP_A)
        guest.takes[1].media, guest.approved = "good.wav", True
        plan = cut_episode(event(guest))
        self.assertEqual([s["media"] for s in plan["segments"] if s["kind"] == "clip"], ["good.wav"])
        _, only = self.talk(PARKING["es"])
        only.approved = True
        self.assertEqual(sum(s["kind"] == "clip" for s in cut_episode(event(only))["segments"]), 1)      # all there is


class Editor(unittest.TestCase):
    def test_episode_has_hosts_clips_and_reasons(self):
        plan = cut_episode(event(story("a", "Sofía", TRIP_A), story("c", "Elena", DANCE), story("b", "Diego", TRIP_B)))
        clips = [s for s in plan["segments"] if s["kind"] == "clip"]
        self.assertEqual([c["story_id"] for c in clips], ["a", "b", "c"])
        self.assertTrue(clips[0]["reason"].startswith("knot:Mazunte"))
        self.assertEqual(clips[2]["reason"], "solo")
        self.assertIn("Mazunte", plan["segments"][1]["text"])

    def test_clip_is_the_guest_s_own_words(self):
        plan = cut_episode(event(story("a", "Sofía", TRIP_A)))
        clip = next(s for s in plan["segments"] if s["kind"] == "clip")
        self.assertIn(clip["text"], TRIP_A)
        self.assertEqual(" ".join(w for w, _ in clip["words"]), clip["text"])      # captions say what is heard
        self.assertTrue(all(0 <= at < clip["seconds"] for _, at in clip["words"]))

    def test_never_over_budget(self):
        long = " ".join(["Aquel viaje fue larguísimo y nadie quería volver."] * 40)
        for n in (1, 3, 12, 40):
            plan = cut_episode(event(*(story(f"s{i}", f"Invitado{i}", long) for i in range(n))))
            self.assertLessEqual(sum(s["seconds"] for s in plan["segments"]), 185, n)
            clips = sum(s["kind"] == "clip" for s in plan["segments"])
            self.assertEqual(clips + sum(s["reason"] == "no_room" for s in plan["skipped"]), n)

    @staticmethod
    def two(sid, guest, first, second, pace=0.4):
        s = story(sid, guest, first, pace=pace)
        s.takes += story(sid + "2", guest, second, pace=pace).takes
        return s

    def clips(self, *stories):
        return [s for s in cut_episode(event(*stories))["segments"] if s["kind"] == "clip"]

    def test_the_answer_goes_before_the_follow_up(self):
        first, second = "Lo mejor fue la comida.", "Bueno, estaba casi todo el club en esa mesa larga del fondo. " * 3
        clips = self.clips(self.two("a", "Sofía", first, second.strip()))
        self.assertEqual([(c["media"], c["reason"]) for c in clips], [("a.wav", "solo"), ("a2.wav", "follow")])
        self.assertEqual(clips[0]["text"], first)

    def test_follow_up_only_when_a_whole_sentence_fits(self):
        long = " ".join(["Aquel viaje fue larguísimo y nadie quería volver."] * 11)       # 35 of the 40 seconds
        clips = self.clips(self.two("a", "Sofía", long, " ".join(["palabra"] * 60) + "."))
        self.assertEqual([c["media"] for c in clips], ["a.wav"])
        self.assertEqual([c["media"] for c in self.clips(self.two("a", "Sofía", DANCE, "Sí. " + long * 2))][0], "a.wav")

    def test_a_knot_told_in_the_follow_up_is_heard(self):
        clips = self.clips(self.two("a", "Sofía", DANCE, TRIP_A), story("b", "Diego", TRIP_B))
        self.assertEqual([c["reason"].split(":")[0] for c in clips], ["answer", "knot", "knot"])
        self.assertIn("Mazunte", clips[1]["text"])
        crowd = [self.two("a", "Sofía", DANCE, TRIP_A), story("b", "Diego", TRIP_B)]
        crowd += [story(f"s{i}", f"Invitado{i}", f"Todo empezó con {w} aquella madrugada.") for i, w in enumerate(
            ("mariachis", "tacos", "lluvia", "globos", "sillas", "perros", "aplausos", "flores", "velas", "zapatos"))]
        mine = [c for c in self.clips(*crowd) if c["story_id"] == "a"]
        self.assertTrue(any("Mazunte" in c["text"] for c in mine))

    def test_two_answers_stay_in_budget(self):
        long = " ".join(["Aquel viaje fue larguísimo y nadie quería volver."] * 20)
        for n in (1, 3, 12, 40):
            plan = cut_episode(event(*(self.two(f"s{i}", f"Invitado{i}", DANCE, long) for i in range(n))))
            self.assertLessEqual(sum(s["seconds"] for s in plan["segments"]), 185, n)
            heard = {s["story_id"] for s in plan["segments"] if s["kind"] == "clip"}
            self.assertEqual(len(heard) + sum(s["reason"] == "no_room" for s in plan["skipped"]), n)

    def test_endless_sentence_is_cut(self):
        plan = cut_episode(event(story("a", "Sofía", " ".join(["palabra"] * 300))))
        self.assertLessEqual(max(s["seconds"] for s in plan["segments"] if s["kind"] == "clip"), 40)

    def test_unapproved_out_and_explained(self):
        plan = cut_episode(event(story("a", "Sofía", TRIP_A, approved=False), story("c", "Elena", DANCE)))
        self.assertNotIn("a", [s["story_id"] for s in plan["segments"]])
        self.assertIn({"guest": "Sofía", "reason": "not_approved"}, plan["skipped"])

    def test_empty(self):
        self.assertEqual(cut_episode(event())["segments"], [])

    def test_birthday_in_english(self):
        e = event(story("a", "Rosa", "We drove to Oaxaca in a tiny car. Nobody slept."), lang="en",
                  honorees=["Marta"], kind="birthday")
        self.assertTrue(cut_episode(e)["segments"][1]["text"].startswith("Now, Rosa"))

    def test_pause_splits_sentences(self):
        self.assertEqual(len(sentences([Word("uno", 0, 1), Word("dos", 3, 4)])), 2)

    def test_names(self):
        self.assertEqual(join_names(["Ana", "Luis", "Iván"], "es"), "Ana, Luis e Iván")


class Audio(unittest.TestCase):
    def test_round_trip_and_cut(self):
        tone = level(read_wav(write_wav(silence(3))))
        self.assertAlmostEqual(seconds(tone), 3, 2)
        self.assertAlmostEqual(seconds(cut(tone, 1, 2)), 1.24, 2)

    def test_resamples(self):
        import io
        import wave
        out = io.BytesIO()
        with wave.open(out, "wb") as w:
            w.setnchannels(2)
            w.setsampwidth(2)
            w.setframerate(48000)
            w.writeframes(b"\x10\x00" * 2 * 48000)
        self.assertAlmostEqual(len(read_wav(out.getvalue())), RATE, delta=2)

    def test_rejects_junk(self):
        for junk in (b"", b"hola", b"RIFF" + b"\0" * 40):
            with self.assertRaises(ValueError):
                read_wav(junk)


if __name__ == "__main__":
    unittest.main()
