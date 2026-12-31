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
        "moment": "{names} recordaron el mismo momento. Empieza {first}.",
        "knot": "{names} mencionaron lo mismo: {topic}. Empieza {first}.",
        "next": "Y así lo cuenta {name}.",
        "solo": "Ahora, {name}.",
        "outro": "Hoy escuchamos a {names}. Gracias por no olvidar.",
        "follow_name": "Mencionaste «{word}». ¿Qué detalle de ese momento no quieres que se olvide?",
        "follow_short": "Cuéntame un poco más: ¿quién más estaba ahí?",
        "follow_face": "¿Y qué cara puso {who}?",
        "follow_faces": "¿Y qué cara pusieron {who}?",
        "follow_all": "¿Y qué cara pusieron los demás?",
        "again_aside": "¿Y eso fue lo más emocionante, o hay algo {of} que les quieras contar a tus nietos?",
        "again_vague": "¿Qué momento {of} te viene primero a la mente?",
        "again_eyes": "Cierra los ojos un segundo: ¿a quién ves y qué está haciendo?",
        "again_photo": "Última pregunta: si guardaras una sola foto de ese día, ¿qué se vería en ella?",
        "tender": "Gracias por contarlo. ¿Qué te gustaría que recordáramos?",
        "of_who": "de {who}", "of_event": "del evento",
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
        "moment": "{names} remembered the same moment. {first} goes first.",
        "knot": "{names} mentioned the same thing: {topic}. {first} goes first.",
        "next": "And this is how {name} tells it.",
        "solo": "Now, {name}.",
        "outro": "Today we heard from {names}. Thank you for not forgetting.",
        "follow_name": "You mentioned “{word}”. Which detail of that moment should never be forgotten?",
        "follow_short": "Tell me a little more: who else was there?",
        "follow_face": "And what was the look on {who}'s face?",
        "follow_faces": "And what was the look on {who}'s faces?",
        "follow_all": "And what was the look on everyone's faces?",
        "again_aside": "And was that the best part, or is there something {of} to tell your grandchildren?",
        "again_vague": "Which moment {of} comes to mind first?",
        "again_eyes": "Close your eyes for a second: who do you see, and what are they doing?",
        "again_photo": "Last question: if you could keep only one photo of that day, what would be in it?",
        "tender": "Thank you for telling that. What would you like us to remember?",
        "of_who": "about {who}", "of_event": "from the event",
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
