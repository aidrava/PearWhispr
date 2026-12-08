"""Vocabulary "term packs" that extend the custom dictionary.

Default packs ship in ``resources/term_packs/<id>.txt``. On first use each is
copied to ``<config>/term_packs/<id>.txt`` so the user can edit it (and reset
it to the shipped copy later). Users can also add their own packs there.
Pack files have one correctly-cased term per line, most important first;
``# name:`` / ``# description:`` header comments name custom packs.

Enabled packs (config ``term_packs.enabled``) are used two ways:

* Prompt/bias: they fill whatever part of ``dictionary.max_words`` the user's
  own terms leave free. Terms recently heard in transcripts go first, then the
  packs take turns (round-robin, packs with recent hits first).
* Case/spelling fix-up: every term with distinctive casing (``GitHub``,
  ``PipeWire``, ``Node.js``, ``Google Meet``, ``HIPAA``) is restored in the
  final transcript, using the full packs rather than the capped prompt subset.
  Plain words (``Steam``, ``Discord``) and short acronyms (``OR``) are left
  alone because they collide with ordinary English.
"""

import logging
import os
import re
import shutil
from collections import OrderedDict
from importlib import resources
from pathlib import Path
from typing import TYPE_CHECKING, Iterable, NamedTuple, Optional

from .utils.paths import config_dir

if TYPE_CHECKING:
    from .ui.config_manager import ConfigManager

logger = logging.getLogger(__name__)

MAX_PACK_BYTES = 1_048_576
MAX_NGRAM = 4
RECENT_TERMS = 40
_EDGE_PUNCT = "\"'“”‘’()[]{}<>,.!?;:…"
# Ordinary words whose acronym/brand casing must not be forced on transcripts.
_NO_FIX = frozenset(
    "head rest solid kiss dry aids jams cogs tofu grub wow mom safe bart moscow mate tips "
    "lead stat load care dash spin bert scan path snap ark sam rag mobs imps vista".split()
)
_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")


class TermPack(NamedTuple):
    id: str
    name: str
    description: str
    builtin: bool = True


PACKS: tuple[TermPack, ...] = (
    TermPack("development", "Software development", "Languages, frameworks, tools and dev jargon"),
    TermPack("design", "Design", "UI/UX, typography and design tools"),
    TermPack("communication", "Business & workplace", "Meetings, management and workplace terms"),
    TermPack("freelancing", "Freelancing", "Clients, contracts, invoicing and platforms"),
    TermPack("politics", "Politics", "Government, policy and political terms"),
    TermPack("finance", "Finance", "Markets, accounting and investing"),
    TermPack("marketing", "Marketing", "Growth, SEO, ads and analytics"),
    TermPack("medical", "Medical", "Clinical, anatomy and pharmaceutical terms"),
    TermPack("legal", "Legal", "Law, contracts and litigation"),
    TermPack("ai_data", "AI & data science", "Machine learning, models and data tools"),
    TermPack("gaming", "Gaming", "Games, platforms and gamer slang"),
    TermPack("linux", "Linux & pearOS", "KDE, Plasma, PipeWire, Wayland, Flatpak and more"),
)
BUILTIN_IDS = frozenset(pack.id for pack in PACKS)


# --------------------------------------------------------------------------- storage


def user_packs_dir() -> Path:
    return Path(config_dir()) / "term_packs"


def _shipped_text(pack_id: str) -> Optional[str]:
    if pack_id not in BUILTIN_IDS:
        return None
    try:
        return (
            resources.files("pearwhispr.resources")
            .joinpath("term_packs", f"{pack_id}.txt")
            .read_text(encoding="utf-8")
        )
    except (OSError, ModuleNotFoundError) as error:
        logger.warning("Could not read shipped term pack %s: %s", pack_id, error)
        return None


def pack_path(pack_id: str) -> Path:
    """Return the user's editable copy, creating it from the shipped pack on first use."""
    path = user_packs_dir() / f"{pack_id}.txt"
    if not path.exists() and pack_id in BUILTIN_IDS:
        text = _shipped_text(pack_id)
        if text is not None:
            try:
                path.parent.mkdir(parents=True, exist_ok=True)
                _atomic_write(path, text)
            except OSError as error:
                logger.warning("Could not copy term pack %s: %s", pack_id, error)
    return path


def _atomic_write(path: Path, text: str) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def _parse(text: str) -> tuple[dict[str, str], list[str]]:
    meta: dict[str, str] = {}
    terms: list[str] = []
    seen: set[str] = set()
    for line in text.splitlines():
        term = line.strip()
        if not term:
            continue
        if term.startswith("#"):
            key, sep, value = term[1:].partition(":")
            if sep and key.strip().lower() in ("name", "description"):
                meta[key.strip().lower()] = value.strip()
            continue
        if len(term) > 200 or term.casefold() in seen:
            continue
        seen.add(term.casefold())
        terms.append(term)
    return meta, terms


_cache: dict[str, tuple[float, int, dict[str, str], tuple[str, ...]]] = {}


def _read(pack_id: str) -> tuple[dict[str, str], tuple[str, ...]]:
    path = pack_path(pack_id)
    try:
        st = path.stat()
    except OSError:
        text = _shipped_text(pack_id)
        if text is None:
            return {}, ()
        meta, terms = _parse(text)
        return meta, tuple(terms)
    cached = _cache.get(pack_id)
    if cached and cached[0] == st.st_mtime and cached[1] == st.st_size:
        return cached[2], cached[3]
    try:
        if st.st_size > MAX_PACK_BYTES:
            raise OSError("term pack file too large")
        meta, terms = _parse(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError) as error:
        logger.warning("Could not read term pack %s: %s", pack_id, error)
        return {}, ()
    _cache[pack_id] = (st.st_mtime, st.st_size, meta, tuple(terms))
    return meta, tuple(terms)


def load_pack(pack_id: str) -> tuple[str, ...]:
    """Return the current (user-edited) terms of a pack."""
    return _read(pack_id)[1]


def list_packs() -> list[TermPack]:
    """Return shipped packs followed by the user's own packs."""
    packs = list(PACKS)
    directory = user_packs_dir()
    try:
        extra = sorted(p.stem for p in directory.glob("*.txt") if p.stem not in BUILTIN_IDS)
    except OSError:
        extra = []
    for pack_id in extra:
        if not _ID_RE.match(pack_id):
            continue
        meta, _terms = _read(pack_id)
        packs.append(
            TermPack(
                pack_id,
                meta.get("name") or pack_id.replace("_", " ").replace("-", " ").title(),
                meta.get("description") or "Your own pack",
                False,
            )
        )
    return packs


def read_pack_text(pack_id: str) -> str:
    try:
        return pack_path(pack_id).read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError):
        return _shipped_text(pack_id) or ""


def save_pack_text(pack_id: str, text: str) -> bool:
    if not _ID_RE.match(pack_id):
        return False
    path = user_packs_dir() / f"{pack_id}.txt"
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        _atomic_write(path, text if text.endswith("\n") else text + "\n")
    except OSError as error:
        logger.warning("Could not save term pack %s: %s", pack_id, error)
        return False
    _cache.pop(pack_id, None)
    return True


def reset_pack(pack_id: str) -> bool:
    """Restore a shipped pack's default terms."""
    text = _shipped_text(pack_id)
    return text is not None and save_pack_text(pack_id, text)


def create_pack(name: str, description: str = "") -> Optional[str]:
    """Create an empty user pack and return its id."""
    base = re.sub(r"[^a-z0-9]+", "_", name.strip().lower()).strip("_")[:48] or "pack"
    pack_id, n = base, 2
    while pack_id in BUILTIN_IDS or (user_packs_dir() / f"{pack_id}.txt").exists():
        pack_id, n = f"{base}_{n}", n + 1
    header = f"# name: {name.strip()}\n# description: {description.strip() or 'Your own pack'}\n"
    return pack_id if save_pack_text(pack_id, header) else None


def delete_pack(pack_id: str) -> bool:
    if pack_id in BUILTIN_IDS or not _ID_RE.match(pack_id):
        return False
    try:
        (user_packs_dir() / f"{pack_id}.txt").unlink()
    except OSError:
        return False
    _cache.pop(pack_id, None)
    return True


# --------------------------------------------------------------------------- config


def enabled_packs(config: "ConfigManager") -> list[str]:
    """Return enabled pack ids in display order, ignoring unknown ids."""
    raw = config.get("term_packs", "enabled", []) or []
    if not isinstance(raw, (list, tuple)) or not raw:
        return []
    wanted = {str(item) for item in raw}
    return [pack.id for pack in list_packs() if pack.id in wanted]


def set_pack_enabled(config: "ConfigManager", pack_id: str, enabled: bool) -> bool:
    """Persist one pack's enablement; roll back on failure."""
    old = enabled_packs(config)
    new = [pid for pid in old if pid != pack_id] + ([pack_id] if enabled else [])
    if not config.set("term_packs", "enabled", new):
        return False
    if config.save_config():
        return True
    config.set("term_packs", "enabled", old)
    return False


# --------------------------------------------------------------------------- matching


def _key(text: str) -> str:
    return " ".join(text.split()).casefold()


def _distinctive(term: str) -> bool:
    """Whether restoring *term*'s casing is safe (won't hit ordinary words)."""
    words = term.split()
    if len(words) > 1:
        return sum(1 for w in words if w[:1].isupper() or any(c.isdigit() for c in w)) >= 2
    if term.casefold() in _NO_FIX:
        return False
    letters = [c for c in term if c.isalpha()]
    if not letters or not any(c.isupper() for c in letters):
        return False
    if any(c.isdigit() for c in term) or any(not c.isalnum() for c in term):
        return True  # Node.js, CS2, A/B, C++
    if all(c.isupper() for c in letters):
        return len(letters) >= 4  # HIPAA, CUDA; not OR / ER / IT
    return any(c.isupper() for c in term[1:])  # GitHub, PipeWire, macOS


class _Index:
    """Lookup tables for one set of enabled packs (rebuilt when files change)."""

    def __init__(self, packs: dict[str, tuple[str, ...]]):
        self.fix: dict[str, str] = {}
        self.owner: dict[str, tuple[str, str]] = {}  # key -> (pack id, canonical)
        self.max_n = 1
        for pack_id, terms in packs.items():
            for term in terms:
                key = _key(term)
                n = len(key.split())
                if n > MAX_NGRAM:
                    continue
                self.max_n = max(self.max_n, n)
                if len(key) >= 3:
                    self.owner.setdefault(key, (pack_id, term))
                if _distinctive(term):
                    self.fix.setdefault(key, term)

    def scan(self, text: str, table: dict) -> list[tuple[int, int, str]]:
        """Greedy longest n-gram matches of *table* keys: (start, end, key)."""
        tokens = []
        for m in re.finditer(r"\S+", text):
            tok, start = m.group(), m.start()
            lead = len(tok) - len(tok.lstrip(_EDGE_PUNCT))
            core = tok.strip(_EDGE_PUNCT)
            if core:
                tokens.append((start + lead, start + lead + len(core), core, core != tok))
        hits, i = [], 0
        while i < len(tokens):
            for n in range(min(self.max_n, len(tokens) - i), 0, -1):
                # inner tokens must not carry punctuation (", " splits phrases)
                if n > 1 and any(t[3] for t in tokens[i : i + n - 1]):
                    continue
                key = " ".join(t[2] for t in tokens[i : i + n]).casefold()
                if key in table:
                    hits.append((tokens[i][0], tokens[i + n - 1][1], key))
                    i += n
                    break
            else:
                i += 1
        return hits


class PackSelector:
    """Per-manager state: index cache plus recently heard pack terms."""

    def __init__(self) -> None:
        self._index: Optional[_Index] = None
        self._index_sig: Optional[tuple] = None
        self.recent: "OrderedDict[str, str]" = OrderedDict()  # key -> canonical
        self.pack_score: dict[str, float] = {}

    def index(self, pack_ids: list[str]) -> _Index:
        packs = {pid: load_pack(pid) for pid in pack_ids}
        sig = tuple((pid, id(terms)) for pid, terms in packs.items())
        if self._index is None or sig != self._index_sig:
            self._index, self._index_sig = _Index(packs), sig
        return self._index

    def fix_and_note(self, text: str, pack_ids: list[str]) -> str:
        """Restore distinctive casing and remember which pack terms were heard."""
        if not text or not pack_ids:
            return text
        index = self.index(pack_ids)
        for key in self.pack_score:
            self.pack_score[key] *= 0.8
        for _s, _e, key in index.scan(text, index.owner):
            pack_id, canonical = index.owner[key]
            self.pack_score[pack_id] = self.pack_score.get(pack_id, 0.0) + 1.0
            self.recent.pop(key, None)
            self.recent[key] = canonical
            while len(self.recent) > RECENT_TERMS:
                self.recent.popitem(last=False)
        out, last = [], 0
        for start, end, key in index.scan(text, index.fix):
            out.append(text[last:start])
            out.append(index.fix[key])
            last = end
        out.append(text[last:])
        return "".join(out)

    def select(self, pack_ids: list[str], limit: int, seen: set[str]) -> list[str]:
        """Pick prompt terms: recently heard first, then round-robin across packs."""
        if limit <= 0 or not pack_ids:
            return []
        result: list[str] = []
        index = self.index(pack_ids)
        for key in reversed(self.recent):
            if len(result) >= limit:
                return result
            if key in index.owner and key not in seen:
                seen.add(key)
                result.append(self.recent[key])
        ordered = sorted(pack_ids, key=lambda pid: -self.pack_score.get(pid, 0.0))
        result.extend(round_robin_terms(ordered, limit - len(result), seen))
        return result


def round_robin_terms(pack_ids: Iterable[str], limit: int, seen: set[str]) -> list[str]:
    """Take up to *limit* terms, one from each pack in turn, skipping *seen* keys."""
    iterators = [iter(load_pack(pid)) for pid in pack_ids]
    result: list[str] = []
    while iterators and len(result) < limit:
        alive = []
        for it in iterators:
            if len(result) >= limit:
                break
            for term in it:
                key = _key(term)
                if key in seen:
                    continue
                seen.add(key)
                result.append(term)
                alive.append(it)
                break
        iterators = alive
    return result
