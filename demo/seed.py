"""Builds the example event. Invented people, synthetic voices, embroidered pictures.

python -m demo.seed --data data     (prints the event id for FMK_DEMO_EVENT)
"""

import argparse
import os
import sys
from pathlib import Path

from forget_me_knot.connectors import connect, connect_reader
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
    # She saw what Tom saw and shares no telling word with him. And first she complains about the parking.
    ("Nora", "aura-2-athena-en", "score", "The scoreboard. We asked them to turn it off",
     "Sorry, I just got here. The traffic was awful, and it took me half an hour to find a place to park.",
     "Oh, that one is easy. I coached those kids. We had just lost seven to nothing, and half of them were crying. "
     "Then I saw flames on the dessert table. Marta put them out in one breath, handed me a plate, "
     "and swore it was supposed to taste like that."),
]


def add_guest(service, event_id, key, name, voice, scene, caption, *answers):
    """Goes through the same interview as anybody else, and leaves when there is nothing more to say."""
    story = service.start_story(event_id, {"guest": name, "caption": caption, "consent": True, "compare": True})
    service.add_photo(event_id, story["id"], story["token"], Path(__file__).with_name(scene + ".jpg").read_bytes())
    for text in answers:
        if service.speech.name == "test":          # the double hears nothing: give it the script
            service.speech.LINES = {"en": text}
        service.add_take(event_id, story["id"], story["token"], service.speech.speak(text, "en", voice))
    service.approve(event_id, key, story["id"], True)


def build(service) -> str:
    made = service.create_event({"kind": "birthday", "title": "Marta turns 60", "honorees": ["Marta"], "lang": "en"})
    event_id, key = made["id"], made["key"]
    event = service.load(event_id)
    event.box_allowed = True
    service.save(event)
    for guest in GUESTS:
        add_guest(service, event_id, key, *guest)
    episode = service.make_episode(event_id, key)
    print(f"episode: {episode['duration']} s, knots: {[k['topics'] for k in episode['knots']]}", file=sys.stderr)
    if service.box:
        print(f"box: {service.archive(event_id, key)['files']} files", file=sys.stderr)
    event = service.load(event_id)
    event.read_only = True
    service.save(event)
    return event_id


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", default=os.environ.get("FMK_DATA", "data"))
    service = Service(parser.parse_args().data, *connect(), Limits(per_visitor=999), reader=connect_reader())
    print(build(service))


if __name__ == "__main__":
    main()
