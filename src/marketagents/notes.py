"""Objaśnienia oznaczeń w gotowym raporcie.

Gdy po wyczerpaniu poprawek raport zawiera oznaczenia, pod raportem pojawia się lista
fragmentów, których nie udało się zweryfikować: dlaczego i gdzie użytkownik może je sprawdzić
(np. numer wiadomości, która podaje liczbę). Lista powstaje z wyniku weryfikacji po jej
zakończeniu, więc nie zmienia ani reguł weryfikatora, ani tego, które fragmenty są oznaczone.
"""

from __future__ import annotations

import re

from marketagents.facts import FactSheet
from marketagents.verifier import Verification

HEADER = "**Fragmenty niezweryfikowane** (oznaczone w tekście):"

# Komunikaty weryfikatora są pisane dla redaktora: część po średniku mówi, jak poprawić tekst.
# Użytkownikowi wystarcza opis problemu.
INSTRUCTION = re.compile(
    r";\s*(?:napisz|nie opisuj|nie pisz|popraw|opisz|podaj|przeredaguj|przytocz|usuń|użyj|"
    r"wstaw|dodaj|zmień|odmień)\b.*$",
    re.DOTALL,
)
NAME_IN_MESSAGE = re.compile(r"wymienia „([^”]+)”, czego nie ma w cytowanych wiadomościach")
PLACEHOLDER_VALUE = re.compile(r"\{\{(\w+)\}\} =")
YEAR = re.compile(r"\b(?:19|20)\d{2}\b")


def _short(sentence: str) -> str:
    plain = re.sub(r"\s+", " ", sentence).strip()
    return plain if len(plain) <= 90 else plain[:87] + "..."


def _news_text(item: dict) -> str:
    return f"{item.get('headline', '')} {item.get('summary', '')}"


def _news_with_year(year: str, news: list[dict]) -> int | None:
    for k, item in enumerate(news, start=1):
        if year in YEAR.findall(_news_text(item)):
            return k
    return None


def _news_with_name(name: str, news: list[dict]) -> int | None:
    """Wiadomość z listy, w której występuje nazwa (z dokładnością do polskiej końcówki)."""
    stem = name[: max(4, len(name) - 3)].lower()
    for k, item in enumerate(news, start=1):
        words = re.findall(r"[\w’'-]+", _news_text(item).lower())
        if any(w.startswith(stem) for w in words):
            return k
    return None


def unverified_notes(
    result: Verification, facts: FactSheet, news: list[dict] | None = None
) -> list[str]:
    """Opisy fragmentów, które zostaną oznaczone w raporcie, wraz ze wskazówką do sprawdzenia."""
    news = news or []
    labels = {f.id: f.label for f in facts}
    notes: list[str] = []
    for n in dict.fromkeys(result.unverified_numbers):
        where = f" w zdaniu „{_short(result.contexts[n])}”" if n in result.contexts else ""
        if n in result.news_hints:
            notes.append(
                f"Liczby {n}{where} nie ma w cytowanej wiadomości; "
                f"podaje ją wiadomość [{result.news_hints[n]}]."
            )
        elif n in result.repeated:
            notes.append(f"Liczba {n}{where} powtarza wartość podaną już w tym zdaniu.")
        elif n in result.suggestions:
            label = labels.get(result.suggestions[n], result.suggestions[n])
            notes.append(
                f"Liczba {n}{where} nie ma wskazanego źródła; tę wartość ma w karcie faktów "
                f"„{label}”, ale nie wiadomo, czy zdanie dotyczy tej wielkości."
            )
        else:
            notes.append(f"Liczby {n}{where} nie ma w karcie faktów ani w cytowanej wiadomości.")
    for year in dict.fromkeys(result.wrong_years):
        k = _news_with_year(year, news)
        hint = f"; rok ten podaje wiadomość [{k}]" if k else ""
        notes.append(
            f"Rok {year} nie odpowiada żadnej dacie w karcie faktów ani w cytowanej "
            f"wiadomości{hint}."
        )
    for date in dict.fromkeys(result.wrong_dates):
        notes.append(f"Daty {date} nie ma w karcie faktów.")
    for issue in result.interpretations:
        text = INSTRUCTION.sub("", issue.message).rstrip(" .;") + "."
        # „{{id}} = 1,3%” w komunikacie dla redaktora: użytkownik zobaczyłby „1,3% = 1,3%”.
        text = PLACEHOLDER_VALUE.sub(lambda m: f"„{labels.get(m.group(1), m.group(1))}” =", text)
        if match := NAME_IN_MESSAGE.search(issue.message):
            k = _news_with_name(match.group(1), news)
            if k:
                text = text[:-1] + f"; nazwa występuje w wiadomości [{k}]."
        notes.append(text)
    for sentence in dict.fromkeys(result.uncited):
        notes.append(f"Zdanie „{_short(sentence)}” nie wskazuje wiadomości, na której się opiera.")
    return notes


def append_notes(draft: str, notes: list[str]) -> str:
    """Lista objaśnień na końcu raportu (przed opisem zakresu danych dopisywanym przez kod)."""
    if not notes:
        return draft
    items = "\n".join(f"- {note}" for note in notes)
    return f"{draft.rstrip()}\n\n{HEADER}\n\n{items}\n"
