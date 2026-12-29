"""Reads the help documents in docs/ and finds the sections that match a question.

Each "## heading" in a .md file becomes one section. Files are re-read
automatically when they change, so the owner can edit them at any time.
"""
import math
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

STOPWORDS = set(
    "a an and any are as at be been but by can could did do does for from get give had has have how i if "
    "im in is it its let me my need of on or our please so some tell than that the their them then there "
    "these they this to up us want was we what whats when where which who why will with would you your yours "
    "about just really much many like know going am not no".split()
)

# Customer words -> words used in the documents.
SYNONYMS = {
    "cost": "price", "charge": "price", "fee": "price", "rate": "price", "expensive": "price",
    "fix": "repair", "mend": "repair", "broken": "repair", "faulty": "repair",
    "clogged": "block", "clog": "block", "unblock": "block", "unclog": "block", "blockage": "block",
    "faucet": "tap", "furnace": "heating", "warranty": "guarantee", "cancellation": "cancel",
    "reschedule": "change", "move": "change", "appointment": "visit", "schedule": "book", "order": "book",
    "location": "area", "zip": "area", "city": "town", "tenant": "renter", "rent": "renter",
    "saturday": "weekend", "sunday": "weekend", "ac": "conditioning",
    "credit": "card", "payment": "pay", "insured": "insurance", "licensed": "license",
}


@dataclass(frozen=True)
class Section:
    id: str
    document: str
    title: str
    text: str


def _stem(word: str) -> str:
    for ending in ("ing", "ed", "es", "s"):
        if word.endswith(ending) and len(word) - len(ending) >= 3 and not word.endswith("ss"):
            word = word[: -len(ending)]
            break
    return word[:-1] if word.endswith("e") and len(word) > 3 else word


_SYNONYM_STEMS = {_stem(k): _stem(v) for k, v in SYNONYMS.items()}


def words(text: str) -> list[str]:
    text = re.sub(r"['\u2019]", "", text.lower()).replace("how much", "price")
    found = re.findall(r"[a-z0-9]+", text)
    stems = [_stem(w) for w in found if w not in STOPWORDS]
    return [_SYNONYM_STEMS.get(s, s) for s in stems]


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def parse_document(name: str, content: str) -> list[Section]:
    title_match = re.search(r"^# (.+)$", content, re.M)
    document = title_match.group(1).strip() if title_match else name
    sections = []
    for block in re.split(r"^## ", content, flags=re.M)[1:]:
        heading, _, body = block.partition("\n")
        if body.strip():
            section_id = f"{_slug(document)}--{_slug(heading)}"
            sections.append(Section(section_id, document, heading.strip(), body.strip()))
    return sections


class Knowledge:
    def __init__(self, folder: Path):
        self.folder = Path(folder)
        self._stamp = None
        self.sections: list[Section] = []
        self.refresh()

    def refresh(self) -> None:
        files = sorted(self.folder.glob("*.md"))
        stamp = tuple((f.name, f.stat().st_mtime_ns, f.stat().st_size) for f in files)
        if stamp == self._stamp:
            return
        sections = [s for f in files for s in parse_document(f.stem, f.read_text(encoding="utf-8"))]
        repeated = sorted(i for i, n in Counter(s.id for s in sections).items() if n > 1)
        if repeated:
            raise ValueError(f"Two sections share the same heading: {', '.join(repeated)}")
        counts = [Counter(words(f"{s.title} {s.title} {s.document} {s.text}")) for s in sections]
        total = len(sections)
        seen_in = Counter(w for c in counts for w in c)
        self._weight = {w: math.log(1 + (total - n + 0.5) / (n + 0.5)) for w, n in seen_in.items()}
        self._unknown_weight = math.log(1 + (total + 0.5) / 0.5)
        self._average = sum(sum(c.values()) for c in counts) / max(total, 1)
        self._indexed = list(zip(sections, counts))
        self.sections = sections
        self._stamp = stamp

    def get(self, section_id: str) -> Section | None:
        return next((s for s in self.sections if s.id == section_id), None)

    def search(self, question: str, limit: int = 6) -> list[tuple[Section, float, float]]:
        """Best sections first, as (section, score, share of the question it covers)."""
        self.refresh()
        query = set(words(question))
        if not query:
            return []
        possible = sum(self._weight.get(w, self._unknown_weight) for w in query)
        results = []
        for section, counts in self._indexed:
            length = sum(counts.values())
            score = covered = 0.0
            for w in query & counts.keys():
                n = counts[w]
                score += self._weight[w] * n * 2.2 / (n + 1.2 * (0.25 + 0.75 * length / self._average))
                covered += self._weight[w]
            if score:
                results.append((section, score, covered / possible))
        return sorted(results, key=lambda r: -r[1])[:limit]
