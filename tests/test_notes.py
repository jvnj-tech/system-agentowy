from marketagents.facts import Fact, FactSheet
from marketagents.notes import HEADER, append_notes, unverified_notes
from marketagents.verifier import verify

NEWS = [
    {"headline": "Comcast portfolio", "summary": "The dividend takes 24% of free cash flow."},
    {"headline": "Comcast Yields 5.6% and Trades at 8 Times Earnings", "summary": ""},
]


def facts() -> FactSheet:
    return FactSheet(
        [
            Fact("ticker", "symbol spółki", "CMCSA"),
            Fact("change_1m", "zmiana kursu w ostatnim miesiącu", 1.3, "%", 1, "technical"),
        ]
    )


def test_note_points_to_news_with_number():
    text = "## Wiadomości\n\nDywidenda wynosi 5,6 % i pochłania 24 % przepływów [1]."
    result = verify(text, facts(), news=NEWS, names=("CMCSA", "Comcast"))
    notes = unverified_notes(result, facts(), NEWS)
    assert any("Liczby 5,6" in n and "podaje ją wiadomość [2]" in n for n in notes)


def test_interpretation_note_without_instruction_and_with_label():
    text = "W ostatnim miesiącu kurs spadł o {{change_1m}}."
    result = verify(text, facts())
    notes = unverified_notes(result, facts())
    assert notes and all("popraw" not in n for n in notes)
    assert "„zmiana kursu w ostatnim miesiącu” =" in notes[0]


def test_append_notes_only_when_needed():
    assert append_notes("Raport.", []) == "Raport."
    assert HEADER in append_notes("Raport.", ["Uwaga."])
