"""Everything the host says. Fixed phrases: the host never makes up a memory."""

KINDS = ("wedding", "birthday", "anniversary", "graduation", "farewell", "together", "other")

PHRASES = {
    "es": {
        "ask": {
            "wedding": "¿Qué momento con {who} cuentas siempre?",
            "birthday": "¿Qué historia de {who} no puede faltar en este cumpleaños?",
            "anniversary": "¿Qué momento de {who} se te quedó grabado?",
            "graduation": "¿Qué viste hacer a {who} para llegar hasta aquí?",
            "farewell": "¿Qué vas a contar de {who} cuando ya no esté por aquí?",
            "together": "¿Qué fue lo que más te gustó?",
            "other": "¿Qué momento con {who} cuentas siempre?",
        },
        "intro": "Esto es Forget-Me-Knot. {title}, en la voz de quienes estuvieron ahí.",
        "knot": "{names} recordaron lo mismo: {topic}. Empieza {first}.",
        "next": "Y así lo cuenta {name}.",
        "solo": "Ahora, {name}.",
        "outro": "Hoy escuchamos a {names}. Gracias por no olvidar.",
        "follow_name": "Mencionaste «{word}». ¿Qué detalle de ese momento no quieres que se olvide?",
        "follow_short": "Cuéntame un poco más: ¿quién más estaba ahí?",
        "follow_face": "¿Y qué cara puso {who}?",
        "follow_faces": "¿Y qué cara pusieron {who}?",
        "follow_all": "¿Y qué cara pusieron los demás?",
        "and": "y", "and_i": "e",
        "card_album": "El álbum, en la voz de quienes estuvieron ahí.",
        "card_note": "Alguien ya dejó su mensaje, en su propia voz.",
    },
    "en": {
        "ask": {
            "wedding": "What story about {who} do you always tell?",
            "birthday": "Which story about {who} has to be told this birthday?",
            "anniversary": "Which moment with {who} stayed with you?",
            "graduation": "What did you see {who} do to get here?",
            "farewell": "What will you tell people about {who} after the goodbye?",
            "together": "What did you like the most?",
            "other": "What story about {who} do you always tell?",
        },
        "intro": "This is Forget-Me-Knot. {title}, told by the people who were there.",
        "knot": "{names} remembered the same thing: {topic}. {first} goes first.",
        "next": "And this is how {name} tells it.",
        "solo": "Now, {name}.",
        "outro": "Today we heard from {names}. Thank you for not forgetting.",
        "follow_name": "You mentioned “{word}”. Which detail of that moment should never be forgotten?",
        "follow_short": "Tell me a little more: who else was there?",
        "follow_face": "And what was the look on {who}'s face?",
        "follow_faces": "And what was the look on {who}'s faces?",
        "follow_all": "And what was the look on everyone's faces?",
        "and": "and", "and_i": "and",
        "card_album": "The album, told by the people who were there.",
        "card_note": "Somebody already left a message, in their own voice.",
    },
}


def join_names(names, lang: str) -> str:
    names = list(names)
    if len(names) < 2:
        return "".join(names)
    last = names[-1].lower()
    use_e = last.startswith(("i", "í", "hi")) and not last.startswith(("hie", "ia", "io"))
    word = PHRASES[lang]["and_i" if use_e else "and"]
    return f"{', '.join(names[:-1])} {word} {names[-1]}"


def opening_question(event) -> str:
    return event.question or PHRASES[event.lang]["ask"][event.kind].format(who=join_names(event.honorees, event.lang))
