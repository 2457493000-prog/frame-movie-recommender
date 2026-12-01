"""AI-assisted catalogue title search. English language names come from CLDR."""
import json
import unicodedata
from functools import lru_cache
from .config import ROOT

CHINESE_LABELS = {
    'zh-hans':'Simplified Chinese','zh-cn':'Simplified Chinese','zh-sg':'Simplified Chinese',
    'zh-hant':'Traditional Chinese','zh-tw':'Traditional Chinese','zh-hk':'Traditional Chinese','zh-mo':'Traditional Chinese',
}

# Read the language-name table once so drawing the Explore filters does not repeatedly
# open the JSON file.
@lru_cache(maxsize=1)
def language_names():
    return json.loads((ROOT/'assets/language_names.json').read_text(encoding='utf-8'))

def language_name(code: str) -> str:
    # Normalize tag spelling so zh_Hant and zh-Hant both select the Traditional Chinese
    # label.
    tag = code.replace('_','-').lower()
    for prefix, name in CHINESE_LABELS.items():
        if tag == prefix or tag.startswith(prefix+'-'):
            return name
    return language_names().get(tag.split('-')[0], 'Unspecified language')

def title_key(value: str) -> str:
    # For example, "  MATRIX " and "Matrix" both become "matrix". NFKC also normalizes
    # forms such as full-width letters.
    return unicodedata.normalize('NFKC',value).strip().casefold()


def search_catalog(catalog, query):
    """Match the stored title for every movie and put exact matches first."""
    # An empty search returns the entire input list. The Explore page can still narrow
    # it with the other controls.
    term = title_key(query)
    if not term:
        return catalog
    # Keep exact and partial matches in separate lists. Searching for "Alien" puts
    # "Alien" before "Alien 3".
    exact = []
    partial = []
    for movie in catalog:
        title = title_key(movie['title'])
        if title == term:
            exact.append(movie)
        elif term in title:
            partial.append(movie)
    return exact + partial
