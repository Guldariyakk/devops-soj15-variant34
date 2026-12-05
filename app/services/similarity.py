"""Мәтіндік ұқсастықты бағалау: TF-IDF + косинустық ұқсастық (оқу прототипі).

Әдіс:
  1. Мәтін кіші әріпке келтіріліп, әріп/сан тізбектері бойынша токендерге бөлінеді.
  2. Қысқа сөздер мен көмекші сөздер (stop words) алынып тасталады.
  3. 1–3 сөздік n-грамдар құрылады: бірлік сөздер тақырыптық ұқсастықты,
     биграм/триграмдар тікелей көшірілген фрагменттерді көрсетеді.
  4. TF = 1 + ln(count) (sublinear), IDF = ln((1 + N) / (1 + df)) + 1 (smoothed),
     вектор L2 бойынша нормаланады.
  5. Косинустық ұқсастық = нормаланған векторлардың скалярлық көбейтіндісі (0..1).

Бұл коммерциялық антиплагиат жүйесі ЕМЕС: интернет көздерімен салыстырмайды,
синонимдер мен аудармаларды анықтамайды.
"""
import math
import re
from collections import Counter
from dataclasses import dataclass

TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)
MIN_TOKEN_LEN = 2
NGRAM_RANGE = (1, 3)
MIN_TOKENS_FOR_CHECK = 5

STOP_WORDS = frozenset(
    """
    және мен бен пен да де та те ал бірақ немесе не әрі сондай ақ осы бұл сол ол олар
    біз сіз мен үшін арқылы туралы бойынша кейін дейін сияқты ретінде болып болады
    болды болса еді екен деп деген қана ғана тек бар жоқ әр барлық кез келген
    и в во на с со по к ко у о об от до за из для что это как не но а или же ли
    the a an and or of to in on for with by is are was were be as at from that this it
    """.split()
)


@dataclass(frozen=True)
class Match:
    doc_id: int
    score: float  # 0..100


def tokenize(text: str) -> list[str]:
    """Мәтінді токендерге бөлу (қазақ, орыс, латын әріптері мен сандар)."""
    tokens = TOKEN_RE.findall((text or "").lower())
    return [t for t in tokens if len(t) >= MIN_TOKEN_LEN and t not in STOP_WORDS]


def ngrams(tokens: list[str], low: int = NGRAM_RANGE[0], high: int = NGRAM_RANGE[1]) -> Counter:
    counts: Counter = Counter()
    for n in range(low, high + 1):
        for i in range(len(tokens) - n + 1):
            counts[" ".join(tokens[i:i + n])] += 1
    return counts


def has_enough_text(text: str) -> bool:
    return len(tokenize(text)) >= MIN_TOKENS_FOR_CHECK


def _tfidf_vectors(term_counts: list[Counter]) -> list[dict]:
    n_docs = len(term_counts)
    df: Counter = Counter()
    for counts in term_counts:
        df.update(counts.keys())
    idf = {term: math.log((1 + n_docs) / (1 + freq)) + 1.0 for term, freq in df.items()}

    vectors = []
    for counts in term_counts:
        vec = {term: (1.0 + math.log(c)) * idf[term] for term, c in counts.items()}
        norm = math.sqrt(sum(v * v for v in vec.values()))
        vectors.append({t: v / norm for t, v in vec.items()} if norm else {})
    return vectors


def cosine(a: dict, b: dict) -> float:
    if not a or not b:
        return 0.0
    if len(a) > len(b):
        a, b = b, a
    return sum(v * b.get(t, 0.0) for t, v in a.items())


def compare(query_text: str, corpus: dict[int, str]) -> list[Match]:
    """query_text мәтінін корпустағы әр құжатпен салыстырып, кему ретімен қайтару.

    corpus: {құжат_id: мәтін}. Мәтіні жеткіліксіз құжаттар есепке алынбайды.
    """
    query_counts = ngrams(tokenize(query_text))
    if not query_counts:
        return []
    ids, counts = [], [query_counts]
    for doc_id, text in corpus.items():
        doc_counts = ngrams(tokenize(text))
        if doc_counts:
            ids.append(doc_id)
            counts.append(doc_counts)
    if not ids:
        return []

    vectors = _tfidf_vectors(counts)
    query_vec = vectors[0]
    matches = []
    for doc_id, vec in zip(ids, vectors[1:]):
        score = max(0.0, min(1.0, cosine(query_vec, vec)))
        matches.append(Match(doc_id=doc_id, score=round(score * 100, 2)))
    matches.sort(key=lambda m: m.score, reverse=True)
    return matches


def similarity_percent(text_a: str, text_b: str) -> float:
    """Екі мәтін арасындағы ұқсастық пайызы (0..100)."""
    result = compare(text_a, {0: text_b})
    return result[0].score if result else 0.0
