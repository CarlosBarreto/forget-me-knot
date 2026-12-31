"""Plain-text helpers for the rules, and for checking what a model claims."""

import re
import unicodedata
from difflib import SequenceMatcher

_STOP = """
a al algo alguien ahora ahi alla aqui ante antes asi aun aunque bien cada casi como con contra creo cual cuando cuanto
de del desde despues dia dias dijo dice donde dos durante e el ella ellas ellos en entonces entre era eramos eran eres es esa esas
ese eso esos esta estaba estabamos estaban estamos estan estar estas este esto estos estoy fue fueron fui fuimos gente gran
habia habian hace hacer hacia hasta hay hemos hizo hola hoy iba ibamos igual ir jamas la las le les llego lo los luego mas me
mejor mi mis misma mismo momento mucha muchas mucho muchos muy nada nadie ni no nos nosotros nunca o otra otras otro otros para
pero persona poco por porque primera primero pues que quien quiero recuerdo se sea ser si siempre sin sobre solo somos son su
sus tambien tan tanto te tenia teniamos tiene tienen toda todas todavia todo todos tres tu tus un una unas uno unos usted
vamos ver vez veces vida ya yo historia anecdota evento fiesta boda cumpleanos felicidades verdad cosa cosas ano anos
about after again all always am an and any are around as at back be because been before being but by came can could day days did
do does down even ever every everyone first for from gave get go going gone good got great had has have he her here him his how i
if in into is it its just knew know last life like little look looked made make many me memory more most much my never new night
no not nothing now of off old on once one only or other our out over party people really remember right said saw say she should
so some someone something still story such than that the their them then there these they thing things think this those three time
times to today together told too took two under until up us very want wanted was way we well went were what when where which
while who why will with without would year years yes yet you your wedding birthday event congratulations
""".split()


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", text).split())


STOPWORDS = frozenset(_STOP)


def stem(word: str) -> str:
    """Only folds plurals; anything smarter would hide why two stories matched."""
    if len(word) > 5 and word.endswith("es"):
        return word[:-2]
    if len(word) > 4 and word.endswith("s"):
        return word[:-1]
    return word


def terms(words, ignore=frozenset()) -> dict:
    """Map each meaningful stem to (shown form, is_name).

    A word counts as a name when it is capitalised in the middle of a sentence.
    """
    found, sentence_start = {}, True
    for word in words:
        shown = word.text.strip(" .,;:!?¡¿\"'«»()…")
        starts, sentence_start = sentence_start, word.text.rstrip("\"'»)").endswith((".", "?", "!", "…"))
        norm = normalize(shown)
        if len(norm) < 4 or " " in norm or norm in STOPWORDS or norm.isdigit():
            continue
        key = stem(norm)
        if key in ignore or norm in ignore:
            continue
        is_name = shown[:1].isupper() and not starts
        if key not in found or (is_name and not found[key][1]):
            found[key] = (shown, is_name)
    return found


def same_word(a: str, b: str) -> bool:
    """Speech recognition can spell one place two ways, so long words may differ a bit."""
    if a == b or a + "e" == b or b + "e" == a:      # golpes loses "es", golpe keeps its "e"
        return True
    return min(len(a), len(b)) >= 6 and a[0] == b[0] and SequenceMatcher(None, a, b).ratio() >= 0.85


def own_words(words, quote, most=5) -> str:
    """The guest's words behind a quote, as they were heard. A quote they never said gives nothing."""
    wanted = normalize(quote) if isinstance(quote, str) else ""
    said = [(normalize(w.text), w.text.strip(" .,;:!?¡¿\"'«»“”()…")) for w in words]
    said = [(plain, shown) for plain, shown in said if plain]
    for i in range(len(said) if wanted else 0):
        for j in range(i + 1, min(i + most, len(said)) + 1):
            if " ".join(plain for plain, _ in said[i:j]) == wanted:
                return " ".join(shown for _, shown in said[i:j])
    return ""
