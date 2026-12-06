from app.services.library.retrieval import Candidate, rank


def cand(doc_id: str, text: str, vec=None, number=None) -> Candidate:
    return Candidate(doc_id, text, number, vec)


def test_a_licence_both_rankings_like_beats_one_only_one_likes():
    # The question points along x and asks for "hmv". A is closest in meaning but never mentions
    # HMV; C is second closest AND is the only licence with the word.
    candidates = [
        cand("A", "Holder: ASHA", [1.0, 0.0]),
        cand("B", "Holder: BILAL", [0.0, 1.0]),
        cand("C", "Vehicle class: HMV", [0.8, 0.6]),
    ]

    hits = rank("hmv", candidates, [1.0, 0.0], k=3)

    assert [h.candidate.document_id for h in hits] == ["C", "A", "B"]
    assert [h.matched_by for h in hits] == ["both", "semantic", "semantic"]
    assert [h.rank for h in hits] == [1, 2, 3]
    assert hits[0].similarity == 0.8


def test_without_a_query_vector_it_is_keyword_search():
    candidates = [cand("A", "Holder: ASHA", [1.0, 0.0]), cand("B", "class HMV", [0.0, 1.0])]

    hits = rank("hmv", candidates, None, k=2)

    assert hits[0].candidate.document_id == "B"
    assert hits[0].matched_by == "keyword" and hits[0].similarity is None


def test_candidates_without_embeddings_still_rank_by_keyword():
    candidates = [cand("A", "class LMV", None), cand("B", "class HMV", [0.6, 0.8])]

    hits = rank("lmv", candidates, [1.0, 0.0], k=2)

    assert [h.candidate.document_id for h in hits] == ["A", "B"]


def test_top_k_limits_the_results():
    candidates = [cand(str(i), f"Holder: P{i}", [1.0 - i / 10, 0.0]) for i in range(5)]
    hits = rank("x", candidates, [1.0, 0.0], k=2)
    assert [h.candidate.document_id for h in hits] == ["0", "1"]


def test_a_small_library_is_returned_in_full_even_if_nothing_matches():
    candidates = [cand("A", "Holder: ASHA"), cand("B", "Holder: BILAL")]

    hits = rank("nationality", candidates, None, k=8)

    assert [h.candidate.document_id for h in hits] == ["A", "B"]  # original order kept
    assert {h.matched_by for h in hits} == {"none"}


def test_nothing_to_rank():
    assert rank("anything", [], [1.0], k=5) == []
