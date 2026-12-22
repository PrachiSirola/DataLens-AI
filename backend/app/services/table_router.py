"""Pick which of the user's tables a question is about, or report ambiguity.

Each meaningful word in the question is matched against table names, column
names and actual cell values. No LLM involved, so routing is the same whether
or not Ollama is reachable.
"""

import re
from dataclasses import dataclass, field
from difflib import get_close_matches

import duckdb

from app.services.duckdb_engine import _user_db_path
from app.services.query_preprocessor import ABBREVIATIONS, _COMMON_WORDS, preprocess_query

MAX_TABLES = 3
NAME, COLUMN, VALUE, SYNONYM = 4, 3, 2, 1  # match strength

SYNONYMS = [
    {"employee", "staff", "worker", "personnel", "workforce"},
    {"absent", "absence"},
    {"revenue", "sale", "amount", "earning", "income"},
    {"customer", "client", "buyer"},
    {"order", "purchase"},
]

_MONTHS = {
    "january", "february", "march", "april", "may", "june", "july",
    "august", "september", "october", "november", "december",
}
# Words that describe the operation rather than the data. Column-like words in
# _COMMON_WORDS ("status", "email", ...) stay meaningful for routing.
STOP_WORDS = (_COMMON_WORDS | {
    "number", "minimum", "maximum", "highest", "lowest", "largest", "smallest",
    "percentage", "percent", "ratio", "mean", "group", "breakdown", "wise",
    "file", "dataset", "sheet", "csv", "excel", "please", "there", "distinct",
    "unique", "different", "summary", "summarize", "analysis", "analyse", "analyze",
    "describe", "explain", "daily", "weekly", "monthly", "yearly", "annual",
    "recent", "latest", "past", "current", "ago", "overall", "across", "everything",
    "schema", "structure", "field", "head", "using", "us", "am", "as", "if",
    "greater", "least", "equal", "above", "below", "without", "except",
    "excluding", "non", "sort", "sorted", "rank", "filter", "export", "grand",
}) - {"name", "email", "phone", "address", "status", "type", "code", "date", "time"}

_ALL_TABLES_RE = re.compile(
    r"\b(?:all|both|every|each|across)\s+(?:of\s+)?(?:the\s+|my\s+)?(?:uploaded\s+)?"
    r"(?:files?|datasets?|tables?|sheets?)\b"
)


def stem(word: str) -> str:
    """Singularise, so 'employees' matches 'employee_id'."""
    word = ABBREVIATIONS.get(word, word)
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 3 and word.endswith("s") and not word.endswith(("ss", "us", "is")):
        return word[:-1]
    return word


def tokens(text: str) -> set[str]:
    return {stem(w) for w in re.findall(r"[a-z0-9]+", text.lower().replace("_", " "))}


def content_terms(question: str) -> set[str]:
    """Stemmed words of the question that say what it is about."""
    return {
        stem(w) for w in re.findall(r"[a-z0-9]+", question.lower().replace("_", " "))
        if len(w) > 1 and not w.isdigit() and w not in STOP_WORDS and stem(w) not in STOP_WORDS
    }


def same_word(a: str, b: str) -> bool:
    return a == b or (min(len(a), len(b)) >= 5 and (a.startswith(b) or b.startswith(a)))


def matches_any(term: str, words: set[str]) -> bool:
    return any(same_word(term, w) for w in words)


def synonyms(term: str) -> set[str]:
    return set().union(*(g for g in SYNONYMS if term in g)) - {term}


@dataclass
class Route:
    tables: list[str] = field(default_factory=list)  # best match first
    ambiguous: list[str] = field(default_factory=list)  # set instead of tables: ask the user


@dataclass
class _Profile:
    columns: set[str]
    name_words: set[str]
    column_words: set[str]
    value_words: dict[str, set[str]]  # column -> words found in its cells

    def strength(self, term: str) -> int:
        if matches_any(term, self.name_words):
            return NAME
        if matches_any(term, self.column_words):
            return COLUMN
        if any(matches_any(term, words) for words in self.value_words.values()):
            return VALUE
        if synonyms(term) & (self.name_words | self.column_words | set().union(*self.value_words.values())):
            return SYNONYM
        return 0


def _load_profiles(user_id: str, table_names: list[str] | None) -> dict[str, _Profile]:
    db_path = _user_db_path(user_id)
    if not db_path.exists():
        return {}
    con = duckdb.connect(str(db_path), read_only=True)
    try:
        profiles = {}
        for (table,) in con.execute("SHOW TABLES").fetchall():
            if table_names and table not in table_names:
                continue
            cols = con.execute(f'DESCRIBE "{table}"').fetchall()
            values = {}
            for name, col_type, *_ in cols:
                if col_type != "VARCHAR":
                    continue
                # shortcut: 5000 distinct values per column, enough for names and categories;
                # query for the question's words directly if larger columns must be searchable
                rows = con.execute(
                    f'SELECT DISTINCT "{name}" FROM "{table}" WHERE length("{name}") <= 60 LIMIT 5000'
                ).fetchall()
                values[name] = set().union(*(tokens(r[0]) for r in rows))
            profiles[table] = _Profile(
                columns={c[0] for c in cols},
                name_words=tokens(table),
                column_words=set().union(*(tokens(c[0]) for c in cols)),
                value_words=values,
            )
        return profiles
    finally:
        con.close()


def _interchangeable(tables: list[str], terms: set[str], profiles: dict[str, _Profile]) -> bool:
    """True when equally good tables should be searched together, not chosen between."""
    first = profiles[tables[0]]
    # Same layout, e.g. one attendance file per month
    if all(
        len(first.columns & profiles[t].columns) >= 0.8 * len(first.columns | profiles[t].columns)
        for t in tables[1:]
    ):
        return True
    # A value such as a person's name, found in the same column of each table
    shared = set.intersection(*(set(profiles[t].value_words) for t in tables))
    return all(
        any(all(matches_any(term, profiles[t].value_words[col]) for t in tables) for col in shared)
        for term in terms
    )


def route_tables(user_id: str, question: str, table_names: list[str] | None = None) -> Route:
    """Choose the table(s) relevant to the question, or list the candidates if unclear."""
    profiles = _load_profiles(user_id, table_names)
    if len(profiles) <= 1:
        return Route(tables=list(profiles))

    cleaned = preprocess_query(question)["cleaned"]
    if _ALL_TABLES_RE.search(cleaned):
        return Route(tables=list(profiles))

    terms = content_terms(cleaned)
    # Years and months only identify a dataset when they are part of its name
    for word in re.findall(r"[a-z0-9]+", cleaned):
        if (word.isdigit() and len(word) == 4 or word in _MONTHS) and any(
            word in p.name_words for p in profiles.values()
        ):
            terms.add(word)

    matched: dict[str, dict[str, int]] = {t: {} for t in profiles}
    vocabulary = set().union(*(p.name_words | p.column_words for p in profiles.values()))
    for term in terms:
        lookup = term
        if not any(p.strength(term) for p in profiles.values()) and len(term) >= 5:
            lookup = next(iter(get_close_matches(term, vocabulary, n=1, cutoff=0.85)), term)
        for table, profile in profiles.items():
            if strength := profile.strength(lookup):
                matched[table][term] = strength

    def score(table: str) -> tuple[int, int]:
        return len(matched[table]), sum(matched[table].values())

    ranked = sorted(profiles, key=score, reverse=True)
    best = ranked[0]
    if not matched[best]:
        return Route(ambiguous=ranked)

    tied = [t for t in ranked if score(t) == score(best) and matched[t].keys() == matched[best].keys()]
    if len(tied) > 1:
        if _interchangeable(tied, set(matched[best]), profiles):
            return Route(tables=tied)
        return Route(ambiguous=tied)

    # Add tables only for words the chosen ones do not cover (cross-table questions)
    selected, covered = [best], set(matched[best])
    for table in ranked[1:]:
        extra = {t for t, strength in matched[table].items() if strength > SYNONYM} - covered
        if extra and len(selected) < MAX_TABLES:
            selected.append(table)
            covered |= extra
    return Route(tables=selected)
