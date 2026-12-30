"""Builds the example event. Invented people, synthetic voices, embroidered pictures.

python -m demo.seed --data data     (prints the event id for FMK_DEMO_EVENT)
"""

import argparse
import os
import sys
from pathlib import Path

from forget_me_knot.connectors import connect
from forget_me_knot.models import Word
from forget_me_knot.service import Limits, Service

GUESTS = [
    ("Rosa", "aura-2-pandora-en", "car", "The Beetle, before the roof gave up",
     "I am her sister, so I get to say this. In eighty nine we drove to Acapulco in our father's old Beetle. "
     "It rained the whole way and the roof leaked. Anybody else would have turned around. "
     "Marta opened an umbrella inside the car and told me to keep driving."),
    ("Diego", "aura-2-apollo-en", "boat", "Our hotel",
     "People ask me when I knew we would be friends for life. It was that first night in Acapulco. "
     "Marta had packed three hats and no tent. So we slept under a fishing boat, "
     "and she made us sing until the rain stopped. It took four hours."),
    ("Elena", "aura-2-andromeda-en", "sew", "Marta's sewing machine, still in her kitchen",
     "My mother finished my graduation dress at six in the morning, on her old Singer. "
     "I found her asleep at the table with a needle in her hand. "
     "Then she washed her face, went to work, and still got to the ceremony before me."),
    ("Tom", "aura-2-arcas-en", "cake", "Marta's smoked chocolate cake",
     "My grandma baked a cake for my soccer team and the candles set the frosting on fire. "
     "Nobody moved. She blew it out, cut the first slice, and said it was smoked chocolate. "
     "We lost the game, but everybody still talks about the cake."),
]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", default=os.environ.get("FMK_DATA", "data"))
    service = Service(parser.parse_args().data, *connect(), Limits(per_visitor=999))
    made = service.create_event({"kind": "birthday", "title": "Marta turns 60", "honorees": ["Marta"], "lang": "en"})
    event_id, key = made["id"], made["key"]
    event = service.load(event_id)
    event.box_allowed = True
    service.save(event)
    for guest, voice, scene, caption, text in GUESTS:
        story = service.start_story(event_id, {"guest": guest, "caption": caption, "consent": True})
        photo = Path(__file__).with_name(scene + ".jpg").read_bytes()
        service.add_photo(event_id, story["id"], story["token"], photo)
        service.add_take(event_id, story["id"], story["token"], service.speech.speak(text, "en", voice))
        if service.speech.name == "test":          # the double hears nothing: put the script in its place
            event = service.load(event_id)
            take = event.stories[-1].takes[0]
            step = take.duration / len(text.split())
            take.words = [Word(w, i * step, (i + 0.9) * step) for i, w in enumerate(text.split())]
            service.save(event)
        service.approve(event_id, key, story["id"], True)
    episode = service.make_episode(event_id, key)
    print(f"episode: {episode['duration']} s, knots: {[k['topics'] for k in episode['knots']]}", file=sys.stderr)
    if service.box:
        print(f"box: {service.archive(event_id, key)['files']} files", file=sys.stderr)
    event = service.load(event_id)
    event.read_only = True
    service.save(event)
    print(event_id)


if __name__ == "__main__":
    main()
