# Forget-Me-Knot

**The podcast your guests make about you.** An agent for weddings, birthdays, graduations and any day worth keeping.

Guests scan a code, pick a photo and tell the story behind it. The agent:

1. **Interviews each guest.** It asks back using something they just said. When the answer is only about the traffic,
   or only kind words, it asks again another way. It stops as soon as there is a moment, and never records more than
   four times.
2. **Ties knots.** When two guests tell the same moment, even in different words, it joins their stories. When they only
   mention the same place or name, it joins them too, and says just that.
3. **Follows loose threads.** If only one guest mentioned a place, it shows it to the next ones: “Rosa mentioned
   Acapulco. Were you there too?”
4. **Cuts an episode of up to three minutes** with the guests' own voices, and files the album.

**Try it:** https://forget-me-knot-b2fci.sprites.app · **[Watch the video](https://www.linkedin.com/feed/update/urn:li:activity:7544166231105490944/)** (53 seconds)

![A guest records a story, the agent asks one thing back, and two stories about Acapulco are tied together](demo/flow.gif)

The example is an invented family with synthetic voices. Look for Nora in the album: she starts with the traffic, the agent asks
again, and what comes out is the night of the burning cake, which Tom had told in other words. That is the knot on the
front page. You can talk to it too: open the example, choose **Try it
yourself** and say "Acapulco", or tell the night of the burning cake as if you had been there. You get a real transcript,
real questions and a real knot. Or complain about the traffic, and see what it asks. Nothing is saved.

## Why it is an agent

Nobody has to run it during the party. It listens to each guest and judges the answer: is there a moment in it, is it
just about the parking, is it something painful? From that it decides what to ask next and when to stop. It also
remembers what only one guest has mentioned, and shows it to the next ones.

People keep two decisions. The organizer includes each story, and presses one button to make the episode and another to
file the album in Box. Everything in between is the agent's: which stories go together, who speaks first, which
sentences are worth the time, what the host says and where to cut. The order, the cuts and the words are rules on purpose:
a language model could make them sound smarter, and it could also make up a memory.

Gemini has two narrow jobs, and nothing it writes is ever shown.

**It judges each answer.** It says what kind of answer a guest gave and points at a few of their own words. It never
writes the question: the app checks that the guest really said those words and puts them in a fixed phrase. On
[120 invented answers](eval/answers.json) it got 117 right and the keyword rules got 84. Half of those answers were used
to improve the rules, which got 52 of that half and 32 of the other. If Gemini is slow, down or out of credit, the rules
take over and the interview goes on.

**It finds the same moment.** One guest says the candles set the frosting on fire; another saw flames on the dessert table.
For each pair Gemini has to point at words of both stories, and the app drops the pair unless each guest really said them. On
[32 invented parties](eval/parties.json) full of decoys, such as two trips to one city in different years, it tied 19 to
22 of the 27 true pairs and none by mistake, in each of four runs. In the half that was not used to adjust the prompt it
tied 8 to 10 of 14. It misses some, and it prefers that to tying two people who remember different things. Shared words alone tied
3 of the 27 and 11 by mistake, so a knot made of shared words only claims that both guests mention the same thing.

## The rest

Organizers pick a cover from a catalogue of twelve embroideries and can send the album as a link. Guests can post on
Instagram, Facebook or X that they left a message. If a link opens inside WhatsApp or another app, where the
microphone often fails, the page says so and helps open it in the phone's own browser.

No guest needs an app or an account. Built for Fly.io Hack-mas 2026.

## It cannot invent a memory

Rules cut every clip, not a language model, and the album shows the reason for each one: the words that prove a shared
moment, or the place both mention. Each guest's answer to the
question goes first; what they said to the agent's follow-up comes next when it fits. An answer that was only about
getting there stays out once there is something better. The host only says fixed phrases, and so does the interviewer.
No guest's voice is cloned.

## Sprites connectors

| Connector | What for |
|---|---|
| **Deepgram** | Writes down each story with word timings, which is where the cuts are made, and voices the host |
| **Gemini** | Judges each answer, so the interviewer knows whether to ask again, and finds guests who tell the same moment. It does not write anything a guest sees |
| **Box** | Keeps the album: photos, recordings, transcripts and the episode. The example album lists what was filed |

The app holds no keys. The Sprites gateway adds them on the way out.

## Privacy

- Nobody can record without agreeing first.
- The organizer reviews every story before it appears in the album.
- Voices go to Deepgram to be written down. The question and the text of the answer go to Gemini, without the guest's
  name, photo or voice. Guests are told before they agree. Stories are compared only if their guests agreed to that.
- Guests can delete their story, also later from the same phone. That also deletes any episode that used it.
- Nothing expires on its own: an event stays on the Sprite until somebody deletes it.
- Only included stories go to Box. The connector cannot delete files, so copies there are removed by hand.
- A guest's public post carries the event's name and cover. Its link does not lead to the album or to any voice.
- Anybody who has the album's link or the event's QR code can open the album. There is no password.
- Photos are redrawn in the browser, which drops their location data.

## Run it

```sh
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m forget_me_knot.server --port 8080
```

Without the variables below it starts in test mode, and the page says so.

| Variable | Value |
|---|---|
| `FMK_CONNECTORS` | `sprites` to use the connectors this Sprite has access to |
| `FMK_BOX_FOR_ALL` | `1` lets every organizer save to your Box. Off by default: on a public page anybody can be one |
| `FMK_PUBLIC_URL` | Public address, used in the QR code |
| `FMK_DATA` | Where events are stored (`data`) |
| `FMK_DAILY_MINUTES` | Most minutes transcribed per day (`120`). Events can use up to three quarters and trying the example up to half, so neither can block the other |
| `FMK_READER` | Optional: `gemini` lets Gemini judge each answer and find shared moments, through its connector. Without it, rules do what they can |
| `FMK_DEMO_EVENT` | Example event linked from the front page |

Example event: `python -m demo.seed`. Its people are invented, its voices are synthetic and its
pictures are drawings that `demo/stitch.py` turns into embroidery. The covers are made the same way.

Tests: `python -m unittest discover -s tests`

## The threads

The knot on the front page is a real square knot. `demo/knot/sim.py` pulled two ropes tight, and the page plays that
simulation back in WebGL (`static/thread.js`, no libraries). While the episode plays, the thread of whoever is speaking
moves with their voice; while a guest records, it moves with the microphone. Without WebGL the page shows a still
picture, and with reduced motion nothing moves.

Font: [Host Grotesk](https://github.com/Element-Type/HostGrotesk), SIL Open Font License (`static/host-grotesk-OFL.txt`).
