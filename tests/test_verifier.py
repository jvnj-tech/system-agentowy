from marketagents.facts import Fact, FactSheet
from marketagents.verifier import mark_unverified, numbers_to_check, parse_number, render, verify

FACTS = FactSheet(
    [
        Fact("close", "kurs", 1234.56, "USD"),
        Fact("rsi_14", "RSI", 61.23, "", 1),
        Fact("change_1m", "zmiana", -3.24, "%", 1),
        Fact("as_of", "data", "2026-10-01"),
    ]
)


def test_parse_number_formats():
    assert parse_number("1 234,56") == 1234.56
    assert parse_number("1 234.56") == 1234.56
    assert parse_number("−3,2") == -3.2


def test_placeholders_only_pass():
    result = verify("Kurs {{close}} na {{as_of}}, RSI(14) = {{rsi_14}}.", FACTS)
    assert result.ok
    assert result.rendered == "Kurs 1 234,56 USD na 2026-10-01, RSI(14) = 61,2."


def test_unknown_placeholder_is_reported():
    result = verify("Wolumen {{volume}}.", FACTS)
    assert result.unknown_ids == ["volume"]
    assert "[brak danych: volume]" in result.rendered


def test_malformed_placeholder_is_reported():
    # Odpowiedź asystenta MAR (pomiary a7fc756) przeszła weryfikację z takim odwołaniem.
    result = verify("Wzrost w ostatnim roku o {{change_4m - brak, więc pomijam}}.", FACTS)
    assert not result.ok
    assert result.unknown_ids == ["change_4m - brak, więc pomijam"]


def test_number_with_letter_suffix_is_not_split():
    # „3,44b” nie może dać liczby „3” (raport VRTX, pomiary bf6dce8); zapis sprawdza reguła formy
    result = verify("Przychody wyniosły 3,44b.", FACTS)
    assert not any("„3”" in m for m in result.issues())


def test_invented_number_is_reported():
    result = verify("RSI wynosi 75,3, a kurs {{close}}.", FACTS)
    assert result.unverified_numbers == ["75,3"]
    assert not result.ok


def test_every_number_outside_references_is_reported():
    text = "Kurs 1 234,56 USD, RSI 61,2, spadek o 3,2% w miesiąc, SMA(200), 52 tygodnie."
    result = verify(text, FACTS)
    assert result.unverified_numbers == ["1 234,56", "61,2", "3,2"]
    assert result.suggestions == {"1 234,56": "close", "61,2": "rsi_14", "3,2": "change_1m"}
    assert "wstaw w jej miejsce odwołanie {{rsi_14}}" in result.issues()[1]


def test_value_of_neighbouring_fact_is_reported():
    # 61 to zaokrąglone RSI wpisane przy kursie, a nie przy RSI.
    result = verify("Kurs {{close}}, a RSI 61.", FACTS)
    assert result.unverified_numbers == ["61"]
    assert result.suggestions == {"61": "rsi_14"}


def test_repeated_value_of_referenced_fact_should_be_removed():
    result = verify("RSI(14) wynosi {{rsi_14}} (ok. 61). Kurs {{close}}.", FACTS)
    assert result.repeated == ["61"]
    assert "usuń ją" in result.issues()[0]


def test_indicator_periods_are_allowed_only_as_plain_integers():
    assert verify("SMA 50 i SMA(200), MACD(12, 26, 9).", FACTS).ok
    assert verify("RSI 50,0 i -14.", FACTS).unverified_numbers == ["50,0", "-14"]


def test_index_names_are_not_numbers():
    assert verify("Kurs {{close}} na tle NASDAQ-100 i S&P 500.", FACTS).ok


def test_numbers_from_fact_labels_are_allowed():
    facts = FactSheet([Fact("change_3m", "zmiana kursu w ostatnich 3 miesiącach", 5.0, "%", 1)])
    assert verify("W ciągu 3 miesięcy kurs wzrósł o {{change_3m}}.", facts).ok
    assert not verify("W ciągu 4 miesięcy kurs wzrósł o {{change_3m}}.", facts).ok


def test_list_markers_and_dates_are_ignored():
    text = "1. Kurs {{close}}\n2. Stan na 2026-10-01"
    assert verify(text, FACTS).ok


def test_mark_unverified():
    rendered = render("RSI 75,3 i 75,30.", FACTS)
    assert mark_unverified(rendered, ["75,3"]) == "RSI 75,3 [niezweryfikowane] i 75,30."
    marked = mark_unverified("RSI 61,2 to ok. 61.", ["61"])
    assert marked == "RSI 61,2 to ok. 61 [niezweryfikowane]."


def test_placeholders_in_code_ticks_render_as_plain_text():
    result = verify("Kurs `{{close}}`, RSI `{{ rsi_14 }}`.", FACTS)
    assert result.ok
    assert result.rendered == "Kurs 1 234,56 USD, RSI 61,2."


def test_unit_repeated_after_placeholder_is_not_duplicated():
    result = verify("Kurs {{close}} USD, zmiana {{change_1m}}%, RSI {{rsi_14}} USD.", FACTS)
    assert result.rendered == "Kurs 1 234,56 USD, zmiana -3,2%, RSI 61,2 USD."


def test_number_in_compound_word_is_allowed_only_for_periods_and_labels():
    facts = FactSheet([*FACTS, Fact("macro_10y", "rentowność 10-letnich obligacji USA", 4.1, "%")])
    assert verify("Rentowność 10-letnich obligacji, 200-sesyjna średnia, raport 10-K.", facts).ok
    assert verify("Kurs zaliczył 5-procentowy wzrost.", facts).unverified_numbers == ["5"]
    assert not verify("Wzrost o 10-15%.", FACTS).ok


def test_compound_with_other_dash_is_allowed():
    facts = FactSheet([*FACTS, Fact("macro_10y", "rentowność 10-letnich obligacji USA", 4.1, "%")])
    assert verify("Rentowność 10\u2011letnich obligacji wynosi {{macro_10y}}.", facts).ok
    assert verify("Rentowność 10\u2013letnich obligacji wynosi {{macro_10y}}.", facts).ok
    assert not verify("Wzrost o 10\u201315%.", FACTS).ok


def test_repeated_number_gives_one_message():
    result = verify("Kurs wzrósł o 7 USD, a potem o 7 USD.", FACTS)
    assert result.unverified_numbers == ["7", "7"]
    assert len([i for i in result.issues() if "„7”" in i]) == 1


def test_mark_unverified_skips_dates():
    text = "Na dzień 2026-10-01 RSI wynosi 10."
    assert mark_unverified(text, ["10"]) == "Na dzień 2026-10-01 RSI wynosi 10 [niezweryfikowane]."


def test_render_html_adds_source_hint():
    facts = FactSheet([Fact("rsi_14", "RSI(14)", 61.23, "", 1, source="Yahoo Finance")])
    html = render("RSI {{rsi_14}}.", facts, html=True)
    assert html == (
        'RSI <span class="fact" tabindex="0" data-zrodlo="RSI(14): Yahoo Finance">61,2</span>.'
    )


def test_mark_unverified_ignores_html_attributes():
    html = '<span class="fact" tabindex="0" data-zrodlo="RSI(14): 14 sesji">61,2</span> i 14.'
    assert mark_unverified(html, ["14"]).endswith("i 14 [niezweryfikowane].")
    assert 'data-zrodlo="RSI(14): 14 sesji"' in mark_unverified(html, ["14"])


def test_years_must_match_dates_in_fact_sheet():
    facts = FactSheet(
        [Fact("as_of", "data", "2026-10-01"), Fact("fy_end", "rok obrotowy", "2025-09-27")]
    )
    assert verify("W 2025 r. i w 2024 r. przychody rosły.", facts).ok
    result = verify("W 2021 r. spółka miała rekordowy rok.", facts)
    assert result.wrong_years == ["2021"]
    assert result.unverified_numbers == []
    assert "Rok 2021" in result.issues()[0]
    assert mark_unverified(result.rendered, result.to_mark).startswith("W 2021 [niezweryfikowane]")


def test_news_sentences_must_cite_existing_items():
    from marketagents.verifier import cite

    facts = FactSheet([Fact("close", "kurs", 100.0, "USD")])
    report = (
        "## Wiadomości\nSpółka zaprzeczyła plotkom o przejęciu konkurenta [2]. "
        "Analitycy uważają, że akcje są tanie. Według [7] popyt słabnie wyraźnie.\n"
        "## Ograniczenia analizy\nDane są niepełne i bez numerów źródeł."
    )
    result = verify(report, facts, news_count=3)
    assert result.uncited == ["Analitycy uważają, że akcje są tanie."]
    assert result.bad_citations == ["7"]
    assert not result.ok and not result.unverified_numbers
    # Bez listy newsów (news_count=None) numery nie są sprawdzane.
    assert verify(report, facts).uncited == []

    news = [
        {
            "source": "Yahoo",
            "published": "2026-10-12 10:00",
            "url": "https://x.example/a",
            "headline": "Zarząd zaprzecza [plotkom]",
        },
        {
            "source": "CNBC",
            "published": "2026-10-11 09:00",
            "url": "https://x.example/b",
            "headline": "Nowy produkt",
        },
    ]
    text = (
        "## Wiadomości\nNowy produkt [2]. Zarząd zaprzeczył [1][2].\n## Ograniczenia analizy\nBrak."
    )
    cited = cite(text, news)
    # Numery od nowa w kolejności cytowania, lista źródeł na końcu sekcji wiadomości.
    assert "Nowy produkt [[1]](https://x.example/b)." in cited
    assert "zaprzeczył [[2]](https://x.example/a)[[1]](https://x.example/b)." in cited
    assert "1. [CNBC, 2026-10-11: Nowy produkt](https://x.example/b)" in cited
    assert "2. [Yahoo, 2026-10-12: Zarząd zaprzecza plotkom](https://x.example/a)" in cited
    assert cited.index("Źródła wiadomości") < cited.index("## Ograniczenia analizy")


def test_index_names_with_narrow_spaces_are_not_numbers():
    facts = FactSheet([Fact("close", "kurs", 100.0, "USD")])
    assert verify("Wycena jest niższa niż mediana S&P 500 i NASDAQ 100.", facts).ok


def test_period_number_used_as_value_is_reported():
    assert verify("Kurs wzrósł o 20%.", FACTS).unverified_numbers == ["20"]
    assert verify("RSI wynosi 50, a kurs {{close}}.", FACTS).unverified_numbers == ["50"]
    facts = FactSheet([Fact("change_3m", "zmiana kursu w ostatnich 3 miesiącach", 5.0, "%", 1)])
    assert verify("W ciągu 3 miesięcy kurs wzrósł o 3%.", facts).unverified_numbers == ["3"]


def test_periods_next_to_indicator_names_and_time_units_are_allowed():
    text = (
        "Średnie SMA 50 i 200 oraz EMA(20), wstęgi Bollingera (20, 2), linia sygnału (9). "
        "Zakres z 52 tygodni, średnia z 200 sesji i zmiana w ciągu 12 miesięcy."
    )
    assert verify(text, FACTS).ok


def test_iso_date_outside_fact_sheet_is_reported():
    assert verify("Stan na 2026-10-01, kurs {{close}}.", FACTS).ok
    result = verify("Spółka ogłosiła wyniki 2026-07-15.", FACTS)
    assert result.wrong_dates == ["2026-07-15"] and not result.ok
    assert "Data 2026-07-15 nie występuje w karcie faktów" in result.issues()[0]
    assert result.to_mark == ["2026-07-15"]


def test_citations_are_checked_in_every_section():
    facts = FactSheet([Fact("close", "kurs", 100.0, "USD")])
    report = "## Podsumowanie\nPopyt słabnie [75].\n## Wiadomości\nNowy produkt [1]."
    result = verify(report, facts, news_count=2)
    assert result.bad_citations == ["75"]
    # bez wiadomości każdy numer jest błędny, ale zdania nie muszą wskazywać źródła
    result = verify("## Wiadomości\nBrak nowych wiadomości.\nZarząd milczy [1].", facts, news=[])
    assert result.bad_citations == ["1"] and result.uncited == []


def test_short_news_sentences_must_cite_a_source():
    facts = FactSheet([Fact("close", "kurs", 100.0, "USD")])
    report = (
        "## Wiadomości\n**Wyniki kwartalne**\nNajważniejsze wątki:\n"
        "Intel przejmuje Nvidię. Nowy produkt [1].\nBrak innych wiadomości."
    )
    assert verify(report, facts, news_count=1).uncited == ["Intel przejmuje Nvidię."]


def test_number_with_unit_is_not_taken_for_a_year():
    facts = FactSheet([Fact("as_of", "data", "2026-10-01"), Fact("close", "kurs", 100.0, "USD")])
    result = verify("Kurs wynosi 2025 USD, a kapitalizacja 2026 mld USD.", facts)
    assert result.unverified_numbers == ["2025", "2026"] and result.wrong_years == []
    assert verify("W 2025 r. kurs wynosił {{close}}.", facts).ok


def test_period_before_time_unit_must_come_from_fact_sheet_or_indicator_window():
    facts = FactSheet(
        [
            Fact("close", "kurs", 100.0, "USD"),
            Fact("high_52w", "najwyższy kurs zamknięcia z 52 tygodni", 120.0, "USD"),
        ]
    )
    assert verify("Kurs jest niższy niż maksimum z 52 tygodni {{high_52w}}.", facts).ok
    assert verify("Średnia z 50 sesji i RSI liczony z 14 sesji.", facts).ok
    assert verify("Wstęgi Bollingera leżą o 2 odchylenia od średniej.", facts).ok
    # zmyślony okres, choć liczby 9 i 14 są okresami wskaźników
    assert verify("Kurs rośnie od 9 sesji.", facts).unverified_numbers == ["9"]
    assert verify("Kurs spadał przez 14 dni z rzędu.", facts).unverified_numbers == ["14"]


def test_number_glued_to_unit_is_reported():
    facts = FactSheet([Fact("close", "kurs", 100.0, "USD")])
    assert verify("Przychody 20mld i wycena 5x wyższa.", facts).unverified_numbers == ["20", "5"]
    assert verify("Zysk 1,5mld.", facts).unverified_numbers == ["1,5"]


def test_numbers_repeating_the_description_of_a_referenced_fact_are_allowed():
    facts = FactSheet(
        [
            Fact("close", "kurs", 100.0, "USD"),
            Fact(
                "range_52w_position",
                "położenie kursu w zakresie z 52 tygodni (0% = minimum, 100% = maksimum)",
                100.0,
                "%",
            ),
            Fact(
                "dist_sma_200",
                "odległość od SMA(200)",
                30.0,
                "%",
                1,
                assessment=(
                    "kurs powyżej średniej w nietypowo dużej odległości na tle ostatnich 3 lat"
                ),
            ),
            Fact("macd_hist", "histogram MACD", 0.4, "", 2),
        ]
    )
    text = (
        "Kurs leży na {{range_52w_position}} zakresu z 52 tyg. (0% to minimum, 100% maksimum). "
        "Odległość {{dist_sma_200}} jest nietypowo duża na tle ostatnich 3 lat. "
        "Histogram MACD {{macd_hist}} jest powyżej 0."
    )
    assert verify(text, facts).ok
    # ta sama liczba bez odwołania do opisanego faktu albo z inną jednostką nadal jest błędem
    assert verify("Kurs wzrósł o 100%.", facts).unverified_numbers == ["100"]
    assert verify("Kurs {{range_52w_position}} wzrósł o 3%.", facts).unverified_numbers == ["3"]


def test_product_number_from_cited_news_is_allowed():
    facts = FactSheet([Fact("close", "kurs", 100.0, "USD")])
    news = [{"source": "Yahoo", "headline": "Apple iPhone 18 Pro delivery times shrink"}]
    assert verify("## Wiadomości\nKrótszy czas dostaw iPhone 18 Pro [1].", facts, news=news).ok
    result = verify("## Wiadomości\nSprzedaż iPhone 17 spadła [1].", facts, news=news)
    assert result.unverified_numbers == ["17"]
    assert "w zdaniu „Sprzedaż iPhone 17 spadła [1].”" in result.issues()[0]


def test_news_sentence_with_card_reference_needs_no_citation():
    facts = FACTS
    report = (
        "## Wiadomości\nW ostatnim miesiącu kurs zmienił się o {{change_1m}}.\n"
        "Rynek jest niespokojny."
    )
    assert verify(report, facts, news_count=1).uncited == ["Rynek jest niespokojny."]


def test_dotted_company_names_do_not_end_sentence():
    # raporty NFLX i MSFT (próba 6a3b030): „Warner Bros. [1].” i „WisdomTree U.S. Dividend”
    from marketagents.sentences import split

    assert (
        len(split("Zakłady na Warner Bros. [1]. Fundusz WisdomTree U.S. Dividend kupił akcje [2]."))
        == 2
    )


def test_mark_unverified_points_to_news_with_number():
    # Zdanie cytuje [6], a liczbę 5,6 podaje wiadomość [13]: oznaczenie wskazuje [13].
    text = "Dywidenda wynosi 5,6 % i jest pokryta w 24 % [6]."
    marked = mark_unverified(text, ["5,6"], {"5,6": 13})
    assert marked == (
        "Dywidenda wynosi 5,6 [niezweryfikowane] (liczbę podaje wiadomość [13]) % "
        "i jest pokryta w 24 % [6]."
    )
    assert mark_unverified(text, ["24"]) == text.replace("24 %", "24 [niezweryfikowane] %")


def test_value_after_indicator_name_is_not_cut_into_period():
    # „2” z „21,38” nie jest parametrem wstęg Bollingera (20, 2), więc liczba zostaje cała.
    allowed = frozenset({2, 20})
    assert numbers_to_check("dolna wstęga Bollingera 21,38 USD", allowed) == ["21,38"]
    assert numbers_to_check("wstęgi Bollingera (20, 2) wynoszą 21,38 USD", allowed) == ["21,38"]
