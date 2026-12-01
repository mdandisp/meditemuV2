from __future__ import annotations

import re
from typing import Iterable

from ir_types import PreprocessingSteps

# Kata negasi sengaja TIDAK dimasukkan ke STOPWORDS. Dalam pencarian medis,
# "demam" dan "tidak demam" tidak boleh berubah menjadi representasi yang sama.
STOPWORDS: set[str] = {
    "yang", "di", "ke", "dari", "pada", "dalam", "untuk", "dengan", "oleh",
    "karena", "akibat", "secara", "tentang", "seperti", "yaitu", "yakni",
    "adalah", "merupakan", "dapat", "bisa", "akan", "telah", "sudah", "sedang",
    "masih", "selalu", "sering", "terkadang", "muncul", "terjadi", "mengalami",
    "dirasakan", "terasa", "gejala", "tanda", "kondisi", "pasien", "penderita",
    "penyakit", "gangguan", "kasus", "seseorang", "orang", "tubuh", "bagian",
    "antara", "lain", "hingga", "sampai", "serta", "juga", "hanya", "lebih",
    "kurang", "sangat", "cukup", "terus", "menerus", "kadang", "dan", "atau",
    "ini", "itu", "saat", "ketika", "jika", "bila", "namun", "tetapi", "tapi",
    "ada", "hari", "bulan", "tahun", "setelah", "sebelum", "selama", "tanpa",
    "melalui", "terhadap", "atas", "bawah",
}

BOOLEAN_KEYWORDS: set[str] = {"and", "or", "not", "dan", "atau", "bukan", "tidak", "(", ")"}
BOOLEAN_TRANSLATION = {
    "dan": "AND",
    "atau": "OR",
    "bukan": "NOT",
    "tidak": "NOT",
}

# Normalisasi istilah nonbaku dan sinonim medis yang memang digunakan pada demo.
# Penggantian dilakukan berdasarkan batas kata agar tidak mengubah bagian kata lain.
MEDICAL_SLANG_DICT: dict[str, str] = {
    "keliyengan": "pusing melayang",
    "kliyengan": "pusing melayang",
    "mual-mual": "mual",
    "muntah-muntah": "muntah",
    "batuk-batuk": "batuk",
    "batuk2": "batuk",
    "gatel-gatel": "gatal",
    "gatel": "gatal",
    "bentol2": "bentol",
    "sesek": "sesak",
    "pileg": "pilek",
    "meriang": "demam",
    "puyeng": "pusing",
    "panas": "demam tinggi",
    "menggigil": "gigil",
    "capek": "lelah",
    "lemes": "lemas",
    "pegel": "pegal linu",
    "mencret": "diare",
    "ambeyen": "wasir hemoroid",
    "migren": "migrain",
    "serangan jantung": "infark miokard jantung",
    "usus buntu": "apendisitis usus buntu",
    "asam urat": "gout arthritis asam urat",
    "darah tinggi": "hipertensi",
    "kencing manis": "diabetes melitus",
    "tbc": "tuberkulosis paru tbc",
    "dbd": "demam berdarah dengue dbd",
}

# Kata yang tidak boleh diubah oleh stemmer sederhana.
PROTECTED_ROOTS: set[str] = {
    "demam", "tinggi", "batuk", "sesak", "bintik", "merah", "sakit", "kepala",
    "nyeri", "dada", "perut", "mual", "muntah", "pusing", "gatal", "bentol",
    "bengkak", "sendi", "jempol", "kaki", "mata", "kuning", "kulit", "lemas",
    "kering", "dahak", "malam", "berat", "turun", "haus", "kencing", "dingin",
    "keringat", "jantung", "napas", "paru", "darah", "infeksi", "virus", "bakteri",
    "radang", "tenggorokan", "amandel", "lambung", "usus", "ginjal", "hati", "saraf",
    "otot", "tulang", "ruam", "pilek", "flu", "influenza", "faringitis", "selesma",
    "diare", "kejang", "pingsan", "stroke", "alergi", "diabetes", "asma", "vertigo",
    "migrain", "hepatitis", "malaria", "dengue", "tifoid", "campak", "pandang", "kabur",
    "telinga", "hidung", "mulut", "lidah", "tidak", "bukan", "not", "and", "or",
}

# Bentuk kata yang sering muncul pada korpus dan dapat dinormalisasi secara eksplisit.
STEM_EXCEPTIONS: dict[str, str] = {
    "merasakan": "rasa",
    "dirasakan": "rasa",
    "berdarah": "darah",
    "pendarahan": "darah",
    "perdarahan": "darah",
    "kemerahan": "merah",
    "pembengkakan": "bengkak",
    "membengkak": "bengkak",
    "kekuningan": "kuning",
    "penurunan": "turun",
    "menurun": "turun",
    "penciuman": "cium",
    "pernafasan": "napas",
    "pernapasan": "napas",
    "bernapas": "napas",
    "berkeringat": "keringat",
    "berdahak": "dahak",
    "makanan": "makan",
    "memakan": "makan",
    "berlebihan": "lebih",
    "berulang": "ulang",
    "menjalar": "jalar",
    "menelan": "telan",
    "berjalan": "jalan",
    "kehilangan": "hilang",
    "hilangnya": "hilang",
    "kelumpuhan": "lumpuh",
    "kesemutan": "semut",
}


def case_folding(text: str) -> str:
    """Mengubah teks menjadi huruf kecil dan membuang spasi tepi."""
    return text.lower().strip() if text else ""


def _replace_slang(text: str) -> str:
    result = text
    for slang, formal in sorted(MEDICAL_SLANG_DICT.items(), key=lambda item: len(item[0]), reverse=True):
        pattern = rf"(?<![a-z0-9]){re.escape(slang)}(?![a-z0-9])"
        result = re.sub(pattern, formal, result)
    return result


def normalize_text(text: str, preserve_boolean: bool = False) -> str:
    """Normalisasi ejaan/sinonim dan karakter. Dalam mode Boolean, operator dipertahankan."""
    processed = _replace_slang(case_folding(text))

    if preserve_boolean:
        for source, operator in BOOLEAN_TRANSLATION.items():
            processed = re.sub(rf"(?<![a-z0-9]){source}(?![a-z0-9])", operator, processed)
        processed = re.sub(r"[^a-z0-9\s()]", " ", processed)
    else:
        processed = re.sub(r"[^a-z0-9\s]", " ", processed)

    return re.sub(r"\s+", " ", processed).strip()


def tokenize(text: str, preserve_boolean: bool = False) -> list[str]:
    if not text:
        return []
    if preserve_boolean:
        return re.findall(r"\(|\)|[a-z]+|[0-9]+", text.lower())
    return re.findall(r"[a-z0-9]+", text.lower())


def remove_stopwords(tokens: Iterable[str], preserve_boolean: bool = False) -> list[str]:
    cleaned: list[str] = []
    for token in tokens:
        lower = token.lower()
        if preserve_boolean and lower in BOOLEAN_KEYWORDS:
            cleaned.append(lower)
        elif lower not in STOPWORDS and len(lower) > 1:
            cleaned.append(lower)
    return cleaned


def stem_token(token: str) -> str:
    """Stemmer konservatif untuk istilah Indonesia; tidak memangkas akhiran '-i'.

    Ini bukan pengganti stemmer morfologis penuh seperti Sastrawi. Aturan dibuat
    konservatif agar istilah medis dan kata seperti 'tinggi' tidak rusak.
    """
    word = token.lower()
    if len(word) <= 2 or word in PROTECTED_ROOTS:
        return word
    if word in STEM_EXCEPTIONS:
        return STEM_EXCEPTIONS[word]

    # Hilangkan partikel/pronomina yang umum, tetapi hanya jika kata tetap memadai.
    for suffix in ("lah", "kah", "tah", "pun", "ku", "mu", "nya"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 4:
            candidate = word[:-len(suffix)]
            if candidate in PROTECTED_ROOTS or len(candidate) >= 4:
                word = candidate
            break

    # Awalan yang relatif aman; tidak menghapus akhiran -i secara generik.
    prefix_rules = (
        ("meny", "s"), ("peny", "s"), ("meng", ""), ("peng", ""),
        ("mem", "p"), ("pem", "p"), ("men", "t"), ("pen", "t"),
        ("ber", ""), ("ter", ""), ("per", ""), ("di", ""), ("ke", ""), ("se", ""),
    )
    for prefix, replacement in prefix_rules:
        if word.startswith(prefix) and len(word) - len(prefix) >= 4:
            candidate = replacement + word[len(prefix):]
            if candidate in PROTECTED_ROOTS or len(candidate) >= 4:
                word = candidate
                break

    # Akhiran -kan/-an hanya dilepas jika kandidat cukup panjang.
    for suffix in ("kan", "an"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 4:
            candidate = word[:-len(suffix)]
            if candidate in PROTECTED_ROOTS or len(candidate) >= 4:
                word = candidate
                break

    return word


def stem_tokens(tokens: Iterable[str], preserve_boolean: bool = False) -> list[str]:
    result: list[str] = []
    for token in tokens:
        lower = token.lower()
        if preserve_boolean and lower in BOOLEAN_KEYWORDS:
            result.append(lower.upper() if lower not in ("(", ")") else lower)
        else:
            result.append(stem_token(lower))
    return result


def preprocess_text(text: str, preserve_boolean: bool = False) -> list[str]:
    normalized = normalize_text(text, preserve_boolean=preserve_boolean)
    tokens = tokenize(normalized, preserve_boolean=preserve_boolean)
    filtered = remove_stopwords(tokens, preserve_boolean=preserve_boolean)
    return stem_tokens(filtered, preserve_boolean=preserve_boolean)


def inspect_preprocessing_steps(text: str) -> PreprocessingSteps:
    casefolded = case_folding(text)
    normalized = normalize_text(text, preserve_boolean=False)
    tokens = tokenize(normalized, preserve_boolean=False)
    filtered = remove_stopwords(tokens, preserve_boolean=False)
    stemmed = stem_tokens(filtered, preserve_boolean=False)
    return {
        "original": text,
        "case_folding": casefolded,
        "normalized": normalized,
        "tokenized": tokens,
        "stopword_removed": filtered,
        "stemmed": stemmed,
        "token_count_before": len(tokens),
        "token_count_after": len(stemmed),
    }

# Stopword minimal Bahasa Inggris untuk teks sumber resmi MedlinePlus.
# Kata negasi (no/not/without/never) sengaja dipertahankan agar makna medis tidak hilang.
ENGLISH_STOPWORDS: set[str] = {
    "a", "an", "the", "and", "or", "but", "if", "then", "than",
    "is", "are", "was", "were", "be", "been", "being", "am",
    "to", "of", "in", "on", "at", "by", "for", "from", "with",
    "as", "into", "about", "after", "before", "during", "through",
    "between", "among", "it", "its", "this", "that", "these", "those",
    "he", "she", "they", "them", "their", "we", "you", "your", "i",
    "who", "which", "what", "when", "where", "how", "can", "could",
    "may", "might", "will", "would", "should", "do", "does", "did",
    "have", "has", "had", "having", "also", "often", "usually", "such",
    "many", "most", "some", "any", "each", "per", "up", "down", "out",
    "over", "under", "more", "less", "very", "much", "because", "while",
    "although", "however", "there", "here", "notably", "one", "two",
}


def preprocess_english_text(text: str) -> list[str]:
    """Tokenize English source text without applying Indonesian stemming.

    This prevents English medical terms from being damaged by Indonesian
    affix-removal rules. Negation words remain searchable.
    """
    if not text:
        return []
    folded = text.lower()
    tokens = re.findall(r"[a-z]+(?:'[a-z]+)?|[0-9]+", folded)
    return [token for token in tokens if token not in ENGLISH_STOPWORDS and len(token) > 1]


def preprocess_query_bilingual(
    text: str,
    english_vocabulary: set[str] | None = None,
) -> list[str]:
    """Preprocess Indonesian queries and safely retain known English source terms.

    The Indonesian pipeline remains the baseline. An English token is appended
    only when the current corpus actually contains it in its English source
    channel. This avoids reintroducing Indonesian stopwords such as ``bawah``
    and ``setelah`` after Indonesian filtering.
    """
    indonesian_tokens = preprocess_text(text)
    if not english_vocabulary:
        return indonesian_tokens
    seen = set(indonesian_tokens)
    english_only = [
        token for token in preprocess_english_text(text)
        if token not in seen and token in english_vocabulary
    ]
    return indonesian_tokens + english_only
