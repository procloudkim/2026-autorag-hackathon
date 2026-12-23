from riskgraph.domain.filing_words import MEANINGS, filing_words


def test_everyday_words_lead_to_the_names_a_filing_uses():
    assert filing_words("태영건설이 보증 서준 돈은 얼마야?")[:1] == ["채무보증금액"]
    assert filing_words("채무보증금액은 얼마인가요?") == []  # the filing's own name needs no help
    assert filing_words("리픽싱 하한이 얼마야?") == ["조정후 전환가액", "조정전 전환가액", "전환가액 조정에 관한 사항", "최저 조정가액"]


def test_each_everyday_word_belongs_to_one_meaning_and_is_written_without_spaces():
    said = [word for _, words in MEANINGS for word in words]
    assert len(said) == len(set(said)) and all(words and names for names, words in MEANINGS)
    assert not any(" " in word or len(word) < 2 for word in said)
