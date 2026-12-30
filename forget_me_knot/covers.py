"""The catalogue of pictures an organizer can put on an event. Drawn in demo/scenes.html, stitched by demo/stitch.py."""

COVERS = ("rings", "birthday", "toast", "cap", "suitcase", "balloons",
          "pinata", "broom", "tree", "candles", "mic", "baby")
USUAL = {"wedding": "rings", "birthday": "birthday", "anniversary": "toast", "graduation": "cap",
         "farewell": "suitcase", "together": "pinata", "other": "balloons"}


def cover_of(event) -> str:
    return event.cover or USUAL[event.kind]
