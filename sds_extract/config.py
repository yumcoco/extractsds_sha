"""Settings, paths and label lists."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE_DIR = ROOT / "llm_cache"
INPUT_DIR = ROOT / "data" / "pdf"
OUTPUT_DIR = ROOT / "output"
EVAL_DIR = ROOT / "evaluation"
LOG_DIR = ROOT / "logs"
GOLDEN_FILE = ROOT / "data" / "golden" / "golden_annotation.json"
RESOURCE_DIR = Path(__file__).resolve().parent / "resources"
PROMPT_FILE = RESOURCE_DIR / "prompt.txt"
SCHEMA_FILE = RESOURCE_DIR / "prompt_schema.json"
CLP_FILE = RESOURCE_DIR / "clp_codes.txt"

# LLM: default temperature, as Google recommends for Gemini 3 models
MODEL = "gemini-3.8-flash"
THINKING_LEVEL = "low"
PROMPT_VERSION = "extract_v3"   # label of resources/prompt.txt; logged, and part of the replay cache key
LLM_ATTEMPTS = 3

# Section headings in several languages; numbers are language-independent
SECTION_WORDS = ["RUBRIEK", "SECTION", "ABSCHNITT", "RUBRIQUE", "SEZIONE", "SECCIÓN", "SEKCJA"]

# Trade-name labels in section 1.1; longest first so "Handelsnaam" wins over "naam"
TRADE_NAME_LABELS = [
    "Handelsnaam", "Productnaam", "Trade name", "Product name", "Handelsname",
    "Produktname", "Nom commercial", "Nom du produit", "Nome commerciale", "Nombre comercial",
]

# Date labels by role; only "revision" fills the revision date
DATE_LABELS = {
    "revision": ["herzien op", "datum herziening", "herzieningsdatum", "revisiedatum",
                 "revision date", "date of revision", "revised on", "überarbeitet am",
                 "überarbeitungsdatum", "date de révision"],
    "print": ["afdrukdatum", "print date", "printing date", "date printed", "druckdatum",
              "date d'impression"],
    "issue": ["datum van uitgave", "uitgiftedatum", "date of issue", "issue date",
              "erstellungsdatum", "date d'émission"],
    "supersedes": ["vervangt versie van", "supersedes", "replaces version of", "ersetzt version vom"],
}

# Month names for written dates (Dutch, English, German)
MONTHS = {
    "jan": 1, "januari": 1, "january": 1, "januar": 1,
    "feb": 2, "februari": 2, "february": 2, "februar": 2,
    "mrt": 3, "maart": 3, "mar": 3, "march": 3, "märz": 3,
    "apr": 4, "april": 4,
    "mei": 5, "may": 5, "mai": 5,
    "jun": 6, "juni": 6, "june": 6,
    "jul": 7, "juli": 7, "july": 7,
    "aug": 8, "augustus": 8, "august": 8,
    "sep": 9, "sept": 9, "september": 9,
    "okt": 10, "oktober": 10, "oct": 10, "october": 10,
    "nov": 11, "november": 11,
    "dec": 12, "december": 12, "dez": 12, "dezember": 12,
}

# Phrases meaning "hazard statements not applicable"
NOT_APPLICABLE = ["niet van toepassing", "not applicable", "nicht anwendbar", "non applicable", "non applicabile"]
