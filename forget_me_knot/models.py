from dataclasses import asdict, dataclass, field

WEAK = ("aside", "vague", "done")       # answers with nothing to keep yet


@dataclass
class Word:
    text: str
    start: float
    end: float


@dataclass
class Take:
    """One recording and what was said in it."""
    media: str
    duration: float
    words: list = field(default_factory=list)
    kind: str = "moment"        # what the interviewer read in it
    asked: str = ""             # the question it answers; empty for the first one

    @property
    def transcript(self) -> str:
        return " ".join(w.text for w in self.words)


@dataclass
class Story:
    id: str
    token: str
    guest: str
    consent_at: str
    caption: str = ""
    photo: str = ""
    question: str = ""
    takes: list = field(default_factory=list)
    approved: bool = False
    compare: bool = False       # the guest agreed that Gemini may compare this story with the others

    @property
    def told(self) -> list:
        """The takes worth hearing: once there is a moment, the traffic on the way there is left out."""
        return [t for t in self.takes if t.kind not in WEAK] or self.takes

    @property
    def words(self) -> list:
        return [w for take in self.told for w in take.words]


@dataclass
class Event:
    id: str
    key_hash: str
    kind: str
    title: str
    honorees: list
    lang: str
    created_at: str
    read_only: bool = False
    box_allowed: bool = False
    question: str = ""        # the organizer's own; empty means the one for this kind of event
    cover: str = ""           # from the catalogue; empty means the usual one for this kind of event
    stories: list = field(default_factory=list)
    episode: dict = field(default_factory=dict)
    archive: dict = field(default_factory=dict)
    moments: list = None      # [{story id: the words that show it}] told by two guests or more; None until somebody looks

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "Event":
        data = dict(data)
        data["stories"] = [
            Story(**{**s, "takes": [
                Take(**{"asked": s["question"] if n else "", **t, "words": [Word(**w) for w in t["words"]]})
                for n, t in enumerate(s["takes"])]})
            for s in data["stories"]]
        return cls(**data)

    def approved(self) -> list:
        return [s for s in self.stories if s.approved and s.takes]
