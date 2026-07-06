import re
from typing import List, Dict, Optional, Any


ORDINAL_TO_INDEX = {
    "first": 1,
    "1st": 1,
    "second": 2,
    "2nd": 2,
    "third": 3,
    "3rd": 3,
    "fourth": 4,
    "4th": 4,
    "fifth": 5,
    "5th": 5,
    "sixth": 6,
    "6th": 6,
    "seventh": 7,
    "7th": 7,
    "eighth": 8,
    "8th": 8,
    "ninth": 9,
    "9th": 9,
    "tenth": 10,
    "10th": 10,
}

AFFIRMATIVE_HINTS = (
    "yes",
    "yeah",
    "yep",
    "sure",
    "ok",
    "okay",
    "go ahead",
    "continue",
    "proceed",
    "that one",
    "do it",
    "please",
    "sounds good",
    "correct",
    "right",
    "confirm",
)


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


def _epic_names(generated_epics: List[Dict[str, Any]]) -> List[str]:
    return [
        epic.get("epic_name", "")
        for epic in generated_epics
        if epic.get("epic_name")
    ]


def _extract_phase_number(text: str) -> Optional[int]:
    lower = _normalize(text)

    match = re.search(r"phase\s*(\d+)", lower)
    if match:
        return int(match.group(1))

    match = re.search(r"(\d+)\s*(?:st|nd|rd|th)?\s*phase", lower)
    if match:
        return int(match.group(1))

    return None


def _extract_ordinal_index(text: str) -> Optional[int]:
    lower = _normalize(text)

    for word, index in ORDINAL_TO_INDEX.items():
        patterns = (
            f"{word} phase",
            f"the {word}",
            f"{word} epic",
            f"{word} one",
        )
        if any(p in lower for p in patterns):
            return index
        if re.search(rf"\b{word}\b", lower):
            return index

    return None


def _is_affirmative_selection(text: str) -> bool:
    lower = _normalize(text)
    if len(lower) > 80:
        return False
    return any(hint in lower for hint in AFFIRMATIVE_HINTS)


def _match_by_full_name(user_input_lower: str, generated_epics: List[Dict[str, Any]]) -> Optional[str]:
    for epic in generated_epics:
        epic_name = epic.get("epic_name", "")
        if not epic_name:
            continue
        lower_name = epic_name.lower()
        if lower_name in user_input_lower or user_input_lower in lower_name:
            return epic_name
    return None


def _match_by_phase_number(
    phase_number: int,
    generated_epics: List[Dict[str, Any]],
) -> Optional[str]:
    matches = []
    for epic in generated_epics:
        if epic.get("phase_number") == phase_number:
            matches.append(epic.get("epic_name", ""))
            continue

        epic_name = epic.get("epic_name", "")
        epic_phase = _extract_phase_number(epic_name)
        if epic_phase == phase_number:
            matches.append(epic_name)

    if len(matches) == 1:
        return matches[0]
    if len(matches) > 1:
        return matches[0]
    return None


def _match_by_ordinal_index(
    index: int,
    generated_epics: List[Dict[str, Any]],
) -> Optional[str]:
    if index < 1 or index > len(generated_epics):
        return None
    return generated_epics[index - 1].get("epic_name")


def _match_by_distinctive_tokens(
    user_input_lower: str,
    generated_epics: List[Dict[str, Any]],
) -> Optional[str]:
    user_tokens = {
        token
        for token in re.findall(r"[a-z0-9]+", user_input_lower)
        if len(token) > 3
    }
    if not user_tokens:
        return None

    best_name = None
    best_score = 0

    for epic in generated_epics:
        epic_name = epic.get("epic_name", "")
        epic_tokens = {
            token
            for token in re.findall(r"[a-z0-9]+", epic_name.lower())
            if len(token) > 3
        }
        score = len(user_tokens & epic_tokens)
        if score > best_score:
            best_score = score
            best_name = epic_name

    if best_score >= 2:
        return best_name
    return None


def resolve_epic_from_user_input(
    user_input: str,
    generated_epics: List[Dict[str, Any]],
    *,
    allow_affirmative_single_epic: bool = True,
) -> Optional[str]:
    """
    Resolve which epic the user selected from natural language.

    Supports full epic titles, phase numbers (phase 1), ordinals (first phase),
    token overlap, and short affirmatives when only one epic exists.
    """
    if not generated_epics or not user_input.strip():
        return None

    user_input_lower = _normalize(user_input)

    matched = _match_by_full_name(user_input_lower, generated_epics)
    if matched:
        return matched

    phase_number = _extract_phase_number(user_input_lower)
    if phase_number is not None:
        matched = _match_by_phase_number(phase_number, generated_epics)
        if matched:
            return matched

    ordinal_index = _extract_ordinal_index(user_input_lower)
    if ordinal_index is not None:
        matched = _match_by_ordinal_index(ordinal_index, generated_epics)
        if matched:
            return matched

    if allow_affirmative_single_epic and len(generated_epics) == 1:
        if _is_affirmative_selection(user_input_lower):
            return generated_epics[0].get("epic_name")

    matched = _match_by_distinctive_tokens(user_input_lower, generated_epics)
    if matched:
        return matched

    return None
