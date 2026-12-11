"""Local bilingual complaint classifier built from curated example phrases."""

from functools import lru_cache

from sklearn.feature_extraction.text import TfidfVectorizer

EXAMPLES = {
    "BOOKING": (
        "cannot book collection slot token unavailable QR code invalid",
        "booking cancelled appointment token not received slot reschedule",
        "முன்பதிவு செய்ய முடியவில்லை டோக்கன் கிடைக்கவில்லை",
        "டோக்கன் ரத்து நேரம் மாற்றம் முன்பதிவு",
    ),
    "STOCK": (
        "rice wheat sugar out of stock commodity shortage unavailable",
        "no ration stock supply exhausted rice and dal",
        "அரிசி சர்க்கரை பருப்பு இருப்பு இல்லை",
        "பொருள் பற்றாக்குறை ரேஷன் சரக்கு இல்லை",
    ),
    "SERVICE": (
        "staff rude shop closed during opening hours long queue waiting",
        "unhelpful worker service delay counter closed staff behavior",
        "கடை மூடப்பட்டுள்ளது ஊழியர் மரியாதை இல்லை",
        "நீண்ட வரிசை காத்திருப்பு சேவை தாமதம்",
    ),
}


@lru_cache(maxsize=1)
def model():
    labels, examples = zip(*((label, example) for label, phrases in EXAMPLES.items() for example in phrases))
    vectorizer = TfidfVectorizer(analyzer="char", ngram_range=(2, 4), strip_accents=None)
    return vectorizer, vectorizer.fit_transform(examples), labels


def suggest_category(text: str) -> str | None:
    vectorizer, examples, labels = model()
    similarities = (vectorizer.transform([text]) @ examples.T).toarray()[0]
    scores = {label: max(score for score, candidate in zip(similarities, labels) if candidate == label)
              for label in EXAMPLES}
    best, second, *_ = sorted(scores, key=scores.get, reverse=True)
    if scores[best] < 0.20 or scores[best] - scores[second] < 0.05:
        return None
    return best
