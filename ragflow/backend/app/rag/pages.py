"""Page numbers named in a question, in English or Bengali.

They mean physical PDF pages (the position in the file), which can differ from
the numbers printed on the pages.
"""

import re
import unicodedata

MAX_PAGES = 5  # a longer range is cut to its first pages

# \d matches Bengali digits too, and int() reads them.
_NUMBER = r"(\d{1,4})"
_TO = r"\s*(?:-|–|—|to\b|and\b|&|থেকে|ও(?![ঀ-৿])|এবং)\s*"
_ITEM = rf"\d{{1,4}}(?:{_TO}\d{{1,4}})*"
_COMMA = r"\s*,\s*(?:(?:and\b|&|ও(?![ঀ-৿])|এবং)\s*)?"
_ONE = rf"({_ITEM})"  # a number or a range
# Numbers or ranges separated by commas. A later number with letters attached
# ("2nd", "৩টি") counts something else.
_LIST = rf"({_ITEM}(?:{_COMMA}{_ITEM}(?![\dA-Za-zঀ-৿]))*)"
_LIST_BEFORE = rf"((?:{_ITEM}{_COMMA})*{_ITEM})"  # the page word follows it
_BENGALI_PAGE = "(?:পৃষ্ঠা|পাতা|পেজ)"  # also matches পৃষ্ঠায়, পৃষ্ঠার, ...
_PATTERNS = [
    re.compile(unicodedata.normalize("NFC", pattern), re.IGNORECASE)
    for pattern in (
        # pages 10, 11 and 12: only the plural takes a comma list
        rf"\bpages\s*(?:numbers?\b|nos?\.?|#)?\s*[:\-]?\s*{_LIST}",
        # page 10, page 10-12, page no. 10, pg 10
        rf"\b(?:page|pg\.?)\s*(?:numbers?\b|no\.?|#)?\s*[:\-]?\s*{_ONE}",
        # 10th page
        r"\b(\d{1,4})(?:st|nd|rd|th)\s+page\b",
        # পৃষ্ঠা ১০, পৃষ্ঠা নম্বর ১০, পেজ নং ১০
        rf"{_BENGALI_PAGE}\s*(?:নম্বর|নং|সংখ্যা)?\s*[:\-]?\s*{_LIST}",
        # ১০ নম্বর পৃষ্ঠা, ১০ম পৃষ্ঠা, ১০ থেকে ১২ পৃষ্ঠা
        rf"{_LIST_BEFORE}\s*(?:নম্বর|নং|তম|ম|য়|র্থ|ষ্ঠ)?\s*(?:-?এর\s*)?{_BENGALI_PAGE}",
    )
]


def requested_pages(question: str) -> list[int]:
    """The pages the question asks about, in order. Empty if it names none."""
    text = unicodedata.normalize("NFC", question)
    pages: set[int] = set()
    for pattern in _PATTERNS:
        for match in pattern.finditer(text):
            for item in match.group(1).split(","):
                numbers = [int(number) for number in re.findall(r"\d+", item)]
                first, last = numbers[0], numbers[-1]
                if first <= last:
                    pages.update(range(first, min(last, first + MAX_PAGES - 1) + 1))
                else:
                    pages.update(numbers)
    return sorted(page for page in pages if page > 0)[:MAX_PAGES]
