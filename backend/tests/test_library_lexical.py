from app.services.library import lexical


def rank(question: str, docs: list[tuple[str, str | None]]) -> list[int]:
    scores = lexical.scores(
        lexical.query_tokens(question), [lexical.document_tokens(t, n) for t, n in docs]
    )
    return sorted(range(len(docs)), key=lambda i: -scores[i])


def test_stop_words_and_punctuation_are_dropped():
    assert lexical.tokens("Which of the licences expire in 2031?") == ["expire", "2031"]


def test_the_rarer_word_decides_the_ranking():
    docs = [
        ("Holder: ASHA RAO\nVehicle class: LMV", None),
        ("Holder: BILAL KHAN\nVehicle class: HMV", None),
        ("Holder: CHEN WEI\nVehicle class: LMV", None),
    ]
    assert rank("who holds an HMV class", docs)[0] == 1


def test_licence_numbers_match_with_or_without_spaces():
    docs = [
        ("Holder: A\nLicence number: MH12 20190001234", "MH12 20190001234"),
        ("Holder: B\nLicence number: DL04 20200005678", "DL04 20200005678"),
    ]
    assert rank("MH12 20190001234", docs)[0] == 0
    assert rank("MH1220190001234", docs)[0] == 0
    assert rank("DL0420200005678", docs)[0] == 1


def test_no_overlap_scores_zero():
    scores = lexical.scores(lexical.query_tokens("nationality"), [lexical.tokens("Holder: ASHA")])
    assert scores == [0.0]


def test_empty_library_scores_nothing():
    assert lexical.scores(["x"], []) == []
