"""The interviewer. Knows what kind of answer it got, decides whether a moment was told, and picks what to ask next.

It judges and it chooses, but it never writes: every question is a fixed phrase, so it cannot put words in anybody's
mouth. It stops as soon as there is a moment, and never records the same guest more than four times.
"""

import re

from .editor import sentences
from .knots import ignored_words
from .models import WEAK
from .phrases import PHRASES, join_names
from .text import normalize, terms

MAX_TAKES = 4                       # the answer and three more tries: nobody gets interrogated at a party
SHORT = 12                          # seconds
ANSWERS = ("moment", "aside", "vague", "tender", "done")


def _any(*groups):
    """Whole words, or beginnings of words when they end in a dash."""
    parts = [p[:-1] + r"\w*" if p.endswith("-") else p for g in groups for p in re.split(r"\s*,\s*", g.strip())]
    return re.compile(r"\b(?:" + "|".join(parts) + r")\b")


CLUES = {
    "es": {
        # Something painful, and only when it is plain: "la perdimos en la pista" and "trabaja en el hospital" are not.
        "tender": _any("murio, murieron, fallec-, funeral, velorio, en paz descanse, la muerte de, su muerte, cancer, "
                       "quimio-, tumor, un infarto, un derrame, el derrame, terapia intensiva, internad-, hospitaliz-, "
                       "estuvo en el hospital, accidente de coche, accidente de auto, accidente de carretera, "
                       "nos divorciamos, me divorcie, divorciando, mi divorcio, su divorcio, enfermedad, muy enfermo, "
                       "muy enferma, luto, no esta con nosotros, no estan con nosotros, no esta entre nosotros",
                       r"(?:perdi|perdio|perdimos) a (?:mi|su|nuestr[oa]) (?:mama|papa|madre|padre|abuel[oa]|espos[oa]|hij[oa]|bebe)(?! (?:en|entre) (?:la|el|una|un))"),
        "joke": _any(r"(?:muer|mor|muri)\w* de (?:la )?(?:risa|hambre|pena|frio|sueno|calor|nervios|ganas|sed|coraje)",
                     r"(?:casi|por poco) (?:\w+ )?(?:da|dio|daba) (?:un )?infarto"),
        # Getting there, waiting, paying.
        "aside": _any("trafic-, estacion-, embotella-, valet, fila, filas, taxi, uber, didi, waze, gps, maps, camion, "
                      "caseta, peaje, gasolina, perdi, nos perdimos, no encontr-, boleto-, caro, cara, carisim-, preci-, "
                      "cobra-, cobro, pagar, pague, bano, banos, senal, wifi, internet, bateria, celular, telefono, "
                      "junta, juntas de trabajo, retras-, demor-, impuntual-, mesero-, volumen, ruido, bocina-, "
                      "microfono, llegue tarde, llegamos tarde, llegue tardisimo, cuadras, vueltas, se hizo tarde, "
                      "acceso, guardia, elevador, sillas, aire acondicionado, cooperacion, cuota, desvelad-, reten, carretera, avenida, "
                      "periferico, desviaci-, cerrada, cerrado, mapa, direccion, lugar para, formad-, formarme, cola para, "
                      "tard- horas, tardamos, tarde como, tarde casi, servicio, parlante-, no se oia, no se escuchaba, grua, "
                      "multa, cajero, efectivo, tarjeta, propina, reserva-, lista de, cargador, sin pila, pila, correo-, mensajes"),
        "weather": _any("llov-, lluvia, frio, calor, clima, hambre, cansad-, sueno, mosquito-, zapatos, tacones, "
                        "me dol-, me duele, dolor, trabaj-, esper-, lejos, tarde, polvo, humedad, viento, helad-, moja-, aburrid-"),
        # Something somebody did or felt.
        "moment": _any("rei, reir-, reimos, rio, rieron, riendo, risa, risas, carcaj-, llor-, lagrim-, abraz-, bail-, "
                       "cant-, beso, besos, besaron, emocion-, sorprend-, sorpres-, aplaud-, brind-, gane, gano, "
                       "ganamos, ganaron, regal-, jugar, jugamos, jugaron, jugando, rompi-, romper, grit-, conoci-, "
                       "enamor-, dijo, dijeron, conto, contaron, orgull-, sonri-, sonrisa, chiste-, broma-, disfraz-, "
                       "karaoke, ensen-, ayud-, cuido, cuidaba, discurso, "
                       "vals, pinata, foto, fotos, juntos, juntas, se cayo, cai, caimos, se subio, le dio, me dio, nos dio, me diste, "
                       "nos diste, aventur-, te quedaste, se quedo conmigo, me quede con, me llevo, me llevaste, nos llevo, "
                       "me presto, me prestaste, me hablo, me hablaste, defendi-, prepar-, cocin-, hizo, hiciste, hicimos, invento, "
                       "se puso, se pusieron, se quito, se paro a, salio corriendo, llego con, aparecio, corrio, corrimos, "
                       "bajo del, apost-, imit-, vesti-, vestid-, pastel, receta, guitarra, mariachi, tocaron, toco"),
        "people": _any("mama, papa, abuel-, herman-, primo, prima, primos, primas, tio, tia, tios, tias, hijo, hija, "
                       "hijos, hijas, niet-, amig-, novi-, espos-, sobrin-, padrin-, madrin-, compadre-, comadre-, "
                       "suegr-, cunad-, companer-, maestr-, ninos, ninas, nino, nina, bebe"),
        "praise": _any("bonit-, padre, padrisim-, bien, buen-, excelent-, increible-, genial-, maravillos-, hermos-, "
                       "lind-, felic-, gracias, gust-, encant-, divertid-, alegr-, bendic-, dios, exito-, dese-, "
                       "queria, quiero, chid-, super, perfect-, organiz-, invit-, pase, paso, pasamos, pasarla, pasen, "
                       "pasando, recuerd-, saber, ocurr-, pregunta, decir, general, momento-, especial-, ambiente, "
                       "fiesta-, boda-, evento, posada, noche, mejor-, amor, vida, salud, vivan, novios, siempre, "
                       "cumple-, mucha-, mucho-, todo-, disfrut-, cari-, agrad-, abrazo, abrazos, felices, verdad, "
                       "pues, este, bueno, creo, digo, nada, siento, tener, estar, estuvo, estuvieron, esta, acuerd-, corazon, tantos, "
                       "tantas, podria, escoger, elegir, normal, gusto, valio, pena, preciso, precios-, emotiv-, inolvidabl-, quedan, "
                       "sinceramente, honestamente, realmente, siempre, gran-, espectacular, detalle-, sigan, sigue, juntos, merec-, "
                       "mejor, persona-, equipo, trabajo, esfuerzo, orgullo, admir-, respeto, cont-, hijole, este, oigan, neta, onda, "
                       "seguro, sepa, mente, viene, ahorita, luego, igual, tambien, fueron, sido, seran, haya, hayan, todas, unic-"),
        "unsure": _any("no se, no sabria, no podria, no me acuerdo, no recuerdo, nada en especial, nada en particular, "
                       "no se me ocurre, son tantos, son tantas, hay tantos, hay tantas, de todo un poco, como siempre"),
        "done": _any("ya es todo, es todo, eso es todo, eso seria todo, nada mas, seria todo, no gracias, paso, ya no"),
    },
    "en": {
        "tender": _any("died, passed away, funeral, cancer, chemo-, tumor, a stroke, the stroke, heart attack, hospice, "
                       "in the icu, no longer with us, isn t with us, not with us, diagnosed with, miscarriage, grief, "
                       "grieving, illness, car accident, car crash, my divorce, our divorce, their divorce, a divorce, "
                       "got divorced, her death, his death, their death, death of",
                       r"(?:she|he|who) passed (?:in|last|this|before)", r"(?:was|were|been) in the hospital",
                       r"i miss (?:him|her)(?: so| every| a lot|$)",
                       r"lost (?:my|his|her|our|their) (?:mom|mother|dad|father|husband|wife|son|daughter|baby|grandma|grandmother|grandpa|grandfather)(?! (?:in|at|on) (?:the|a))"),
        "joke": _any(r"(?:died|dying|die) (?:of |from )?(?:laughing|laughter|embarrass\w*|hunger|thirst|to)",
                     r"(?:phone|battery|car|engine|music|speaker|lights) (?:\w+ )?died",
                     r"(?:almost|nearly) (?:had|got|gave \w+) a heart attack"),
        "aside": _any("traffic, park-, parking, valet, line, lines, queue, taxi, cab, uber, lyft, waze, gps, maps, bus, "
                      "highway, freeway, exit, toll, gas, got lost, couldn t find, expensive, price-, pricey, pay, paid, "
                      "cost, bathroom-, restroom-, signal, wifi, wi fi, battery, charger, phone, email-, meeting-, "
                      "late, delay-, elevator, coat check, volume, loud, noise, noisy, speakers, microphone, blocks, "
                      "ticket-, security, address, directions, waiter-, bar tab, road, avenue, street, detour, closed, circles, "
                      "drove around, garage, meter, towed, seat, seats, seated, served, service, app, credit card, cash, tip, "
                      "reservation, sign in, check in, train, subway, flight, layover, speaker, ac, air conditioning, crowded"),
        "weather": _any("rain-, cold, freezing, heat, hot, weather, snow, hungry, starving, tired, exhausted, sleepy, "
                        "shoes, heels, feet, back hurt, headache, hurt, hurts, work, boss, wait-, far, humid, mosquito-, wind, windy, "
                        "soaked, boring, bored, starv-"),
        "moment": _any("laugh-, cried, crying, cry, tears, hug-, danc-, sang, sing, singing, kiss-, surpris-, "
                       "applau-, clap-, toast, toasted, won, gift-, played, playing, broke, scream-, yell-, met, "
                       "fell, told, said, told us, proud, smil-, joke, jokes, joking, costume-, karaoke, taught, helped, "
                       "speech, photo, photos, picture, gave, held, together, jumped, walked, prank-, whisper-, stayed, keeping score, "
                       "carried, brought, wore, wearing, dressed, cooked, baked, made me, made us, made him, made her, showed up with, "
                       "ran, climbed, threw, caught, lit, stood up, grabbed, pulled, slipped, spilled, dropped, snuck, stole, bet, "
                       "imitat-, impression, guitar, mariachi, recipe, cake, drove me, drove us, picked me up, called me, asked me, "
                       "taught, teaching, saved, fixed, lent, wrote, letter, hid, chased, dared"),
        "people": _any("mom, mother, dad, father, grandm-, grandp-, grandf-, brother-, sister-, cousin-, uncle-, "
                       "aunt-, son, daughter-, friend-, wife, husband, niece-, nephew-, godfather, godmother, "
                       "teacher-, kid, kids, child, children, baby"),
        "praise": _any("beautiful-, nice-, great, lovely, wonderful-, amazing-, awesome, fantastic, perfect-, fun, "
                       "happy, congrat-, thank-, love-, enjoy-, best, wish-, everything, special, blessed, bless, "
                       "party, wedding, event, birthday, evening, night, memor-, favorite, honest-, guess, idea, know, "
                       "think, thing-, say, really, pretty, whole, vibe-, organiz-, invit-, host-, moment-, good, "
                       "cheers, luck, joy, happiness, world, deserve-, everyone, everybody, just, maybe, sure, question, "
                       "sorry, liked, like, cool, super, hope, future, always, remember, fondly, unforgettable, stay-, heart-, forever, "
                       "many, couldn, could, possibly, pick, choose, working, even, worth, gorgeous, emotional, bottom, fine, same, "
                       "usual, come-, came, mind, nothing, thing, stuff, hmm, well, yeah, okay, absolutely, truly, such, stunning, "
                       "elegant, classy, incredible, outstanding, proud, admir-, respect-, team, effort, detail-, rest, full, "
                       "years, year, more, many, person, people, couple, guys, folks, feel, felt, looks, looked, looking, forward"),
        "unsure": _any("i don t know, dunno, not sure, can t think, couldn t pick, can t pick, nothing really, nothing comes, "
                       "no idea, so many, too many, a bit of everything, same as usual, same as always, hard to say"),
        "done": _any("that s all, that s it, that is all, that is it, nothing else, no thanks, no thank you, pass, "
                     "i m good, i m done"),
    },
}


def _tells(clues, sentence, has_name) -> bool:
    """A sentence holds a moment when somebody does or feels something; a mere place or person needs a clear road."""
    did, way = len(clues["moment"].findall(sentence)), len(clues["aside"].findall(sentence))
    if did:
        return did >= way or bool(clues["people"].search(sentence)) and way < 2
    return not way and bool(has_name or clues["people"].search(sentence))


def moments(event, words) -> list:
    """The words of the sentences that tell something."""
    clues, ignore, out = CLUES[event.lang], ignored_words(event), []
    for part in sentences(words):
        named = any(is_name for _, is_name in terms(part, ignore).values())
        text = normalize(" ".join(w.text for w in part))
        if _tells(clues, text, named) and not clues["unsure"].search(text):
            out += part
    return out


def read_answer(event, words) -> str:
    """What kind of answer this is, by rules alone: what we use when Gemini is not there. See eval/."""
    clues, text = CLUES[event.lang], normalize(" ".join(w.text for w in words))
    if clues["tender"].search(clues["joke"].sub(" ", text)):
        return "tender"
    if moments(event, words):
        return "moment"
    if clues["done"].search(text) and len(words) < 12:
        return "done"
    # From here on, a doubt counts as a moment: asking somebody whether their story mattered is worse than missing one.
    praise, way = len(clues["praise"].findall(text)), len(clues["aside"].findall(text))
    if way and not clues["people"].search(text):
        return "aside" if way + len(clues["weather"].findall(text)) > 1 or way * 2 >= praise else "vague"
    if clues["unsure"].search(text):
        return "vague"
    # Nothing we know about: it only counts as a moment if something concrete is left after the kind words.
    left = [shown for shown, _ in terms(words, ignored_words(event)).values() if not clues["praise"].fullmatch(normalize(shown))]
    return "moment" if left else "vague"


def own_words(words, quote) -> str:
    """The guest's words behind a quote, as they were heard. A quote they never said gives nothing."""
    wanted = normalize(quote)
    said = [(normalize(w.text), w.text.strip(" .,;:!?¡¿\"'«»“”()…")) for w in words]
    for i in range(len(said) if wanted else 0):
        for j in range(i + 1, min(i + 5, len(said)) + 1):
            if " ".join(n for n, _ in said[i:j]) == wanted:
                return " ".join(shown for _, shown in said[i:j])
    return ""


def next_question(event, story, quote="") -> str:
    """The next fixed phrase, or nothing when the interview is over."""
    say, takes, last = PHRASES[event.lang], story.takes, story.takes[-1]
    if len(takes) >= MAX_TAKES:
        return ""
    if last.kind == "tender":
        return "" if any(t.kind == "tender" for t in takes[:-1]) else say["tender"]
    weak = sum(t.kind in WEAK for t in takes)
    if last.kind in WEAK:
        if weak < len(takes) or (last.kind == "done" and weak > 1):      # there is a moment already, or they want to stop
            return ""
        first = _about(event, say["again_aside" if last.kind == "aside" else "again_vague"])
        return (first, say["again_eyes"], say["again_photo"])[weak - 1]
    if len(takes) - weak > 1:
        return ""
    if quote:
        return say["follow_name"].format(word=quote)
    if last.duration < SHORT:
        return say["follow_short"]
    names = [shown for shown, is_name in terms(moments(event, last.words), ignored_words(event)).values() if is_name]
    if names:
        return say["follow_name"].format(word=names[0])
    if not event.honorees:
        return say["follow_all"]
    return say["follow_faces" if len(event.honorees) > 1 else "follow_face"].format(who=join_names(event.honorees, event.lang))


def _about(event, phrase) -> str:
    say = PHRASES[event.lang]
    return phrase.format(of=say["of_who"].format(who=join_names(event.honorees, event.lang)) if event.honorees else say["of_event"])
