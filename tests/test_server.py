from ibog_mcp.server import _extract_keywords, _extract_phrases


def test_extract_keywords_from_study_description() -> None:
    description = "Testen omhandler cellens organeller, membrantransport, fordøjelsessystemet og reproduktion."
    keywords = _extract_keywords(description)
    assert "cellens" in keywords
    assert "organeller" in keywords
    assert "membrantransport" in keywords


def test_extract_phrases_from_study_description() -> None:
    description = "Testen omhandler cellens organeller, membrantransport, fordøjelsessystemet og reproduktion."
    phrases = _extract_phrases(description)
    assert "cellens organeller" in phrases
    assert "membrantransport" in phrases
    assert "fordøjelsessystemet" in phrases
