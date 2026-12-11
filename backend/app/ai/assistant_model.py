"""Bilingual intent classifier for the supported ration-service questions."""
from functools import lru_cache

from sklearn.feature_extraction.text import TfidfVectorizer

EXAMPLES = {
    "tokens": (
        "show my token booking appointment collection qr status",
        "when is my ration pickup slot and token number",
        "எனது டோக்கன் முன்பதிவு நிலை என்ன",
        "ரேஷன் வாங்கும் நேரம் டோக்கன் எண்",
    ),
    "stock": (
        "what stock is available rice sugar wheat dal inventory",
        "is rice in stock at this shop commodity availability",
        "இந்த கடையில் அரிசி சர்க்கரை இருப்பு உள்ளதா",
        "கடையில் பொருள் சரக்கு இருப்பு என்ன",
    ),
    "entitlements": (
        "my monthly entitlement ration allocation remaining balance",
        "how much ration can i collect what is left this month",
        "எனது மாதாந்திர ஒதுக்கீடு மீதம் எவ்வளவு",
        "எனக்கு எவ்வளவு ரேஷன் கிடைக்கும் உரிமை மீதி",
    ),
    "shops": (
        "find ration shop address opening hours location nearest shop",
        "where is the shop what time does it open",
        "ரேஷன் கடை முகவரி எங்கே திறக்கும் நேரம்",
        "நியாய விலை கடை இடம் வேலை நேரம்",
    ),
}


@lru_cache(maxsize=1)
def model():
    labels, examples = zip(*((label, example) for label, phrases in EXAMPLES.items() for example in phrases))
    vectorizer = TfidfVectorizer(analyzer="char", ngram_range=(2, 4))
    return vectorizer, vectorizer.fit_transform(examples), labels


def classify(question: str) -> str | None:
    vectorizer, examples, labels = model()
    scores = (vectorizer.transform([question]) @ examples.T).toarray()[0]
    best = int(scores.argmax())
    competing = max(score for score, label in zip(scores, labels) if label != labels[best])
    return labels[best] if scores[best] >= 0.18 and scores[best] - competing >= 0.035 else None
