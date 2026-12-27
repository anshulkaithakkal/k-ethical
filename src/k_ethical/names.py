"""Compare party names as lawyers write them with the names in the public data."""

import re

_NOISE = frozenset(
    "the of and by for in on to at a an or ors anr others another other etc ms mr mrs smt shri sri km kumari dr"
    " ltd limited pvt private co company corp corporation inc llp through thr lrs dead rep represented no nos"
    " its his her secretary versus vs retd".split()
)
_LONG_FORMS = {
    "uoi": "union india", "govt": "government", "comm": "commissioner", "commr": "commissioner",
    "ap": "andhra pradesh", "hp": "himachal pradesh", "mp": "madhya pradesh", "up": "uttar pradesh",
    "tn": "tamil nadu", "wb": "west bengal", "uk": "uttarakhand", "jk": "jammu kashmir",
}  # fmt: skip
# Names that alone say little about which case is meant.
_COMMON = frozenset(
    "state union india government singh kaur kumar kumari devi sharma lal ram verma gupta commissioner"
    " collector andhra pradesh himachal madhya uttar tamil nadu west bengal uttarakhand jammu kashmir punjab"
    " haryana bihar kerala karnataka maharashtra gujarat rajasthan orissa odisha assam delhi goa telangana"
    " jharkhand chhattisgarh".split()
)


def name_words(name: str) -> list[str]:
    """The words of a name that matter, in one common form: "D. K. Basu" and "DK Basu" are the same."""
    words = re.findall(r"[a-z0-9]+", re.sub(r"['\u2019]", "", name.lower()))
    joined: list[str] = []
    initials = False
    for word in words:
        single = len(word) == 1 and word.isalpha()
        if single and initials:
            joined[-1] += word
        else:
            joined.append(word)
        initials = single
    words = " ".join(_LONG_FORMS.get(w, w) for w in joined).split()
    return [w for w in words if w not in _NOISE and len(w) > 1]


def _sound(word: str) -> str:
    """One spelling for the usual ways to write an Indian name in English, such as Bharati, Bharathi.

    Only spellings of the same sound are joined. Harminder and Parminder stay different people.
    """
    for old, new in (("ph", "f"), ("w", "v"), ("ee", "i"), ("oo", "u"), ("y", "i")):
        word = word.replace(old, new)
    word = re.sub(r"(?<=[bcdgjkpt])h", "", word)
    return re.sub(r"(.)\1+", r"\1", word)


def same_party(cited: str, actual: str) -> bool:
    """Whether every word of a cited name is in the actual one."""
    have = {_sound(w) for w in name_words(actual)}
    wanted = {_sound(w) for w in name_words(cited)}
    return bool(wanted) and wanted <= have


def names_fit(left: str, right: str, petitioner: str, respondent: str) -> bool | None:
    """Whether a case as cited has the parties of an actual case, in either order.

    None if the names cannot tell: there are none, or only very common ones such as "Singh v. State".
    """
    if not (left and right):
        return None
    if not (
        (same_party(left, petitioner) and same_party(right, respondent))
        or (same_party(left, respondent) and same_party(right, petitioner))
    ):
        return False
    cited = set(name_words(left)) | set(name_words(right))
    if cited <= _COMMON and cited != set(name_words(petitioner)) | set(name_words(respondent)):
        return None
    return True
