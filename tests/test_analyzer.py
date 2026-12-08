"""Тесты алгоритмов анализа и экспорта отчётов."""

import csv

import pytest

from services.report_exporter import export_report
from services.text_analyzer import (
    SENTIMENT_NEGATIVE, SENTIMENT_NEUTRAL, SENTIMENT_POSITIVE,
    EmptyTextError, TextAnalyzer, detect_sentiment,
)

STOP_WORDS = {"и", "в", "на", "это", "the", "a"}


@pytest.fixture
def analyzer():
    return TextAnalyzer(STOP_WORDS)


def test_frequencies_are_filtered_sorted_and_relative(analyzer):
    text = "Кот и пёс. КОТ на окне, это кот! Пёс в доме."

    result = analyzer.analyze(text)

    assert [(f.word, f.count) for f in result.frequencies] == [
        ("кот", 3), ("пёс", 2), ("доме", 1), ("окне", 1),
    ]
    assert result.frequencies[0].relative_freq == pytest.approx(42.86)
    assert sum(f.relative_freq for f in result.frequencies) == pytest.approx(100, abs=0.1)

    unfiltered = analyzer.analyze(text, filter_stop_words=False)
    assert "на" in {f.word for f in unfiltered.frequencies}
    assert "в" not in {f.word for f in unfiltered.frequencies}  # длина 1


def test_hashtags_mentions_links_and_emails(analyzer):
    text = (
        "Отпуск! #Море #море #лето2026 @anna_k, пиши на mail@example.com "
        "или смотри https://example.com/page#section @anna_k #2026"
    )

    result = analyzer.analyze(text)

    assert result.hashtags == [("#море", 2), ("#лето2026", 1)]
    assert result.mentions == [("@anna_k", 2)]
    words = {f.word for f in result.frequencies}
    assert not words & {"море", "example", "anna", "section", "mail"}


def test_water_sentences_readability_and_reading_time(analyzer):
    result = analyzer.analyze("Это кот. И это пёс!\nОни дома")

    assert result.word_count == 7
    assert result.water_percent == pytest.approx(3 / 7 * 100, abs=0.1)
    assert result.sentence_count == 3
    assert 0 <= result.readability_score <= 100

    long_result = analyzer.analyze("слово " * 360)
    assert long_result.reading_time_min == pytest.approx(2.0)
    assert long_result.reading_time_text == "2 мин 00 сек"


def test_sentiment_with_negation():
    tokenize = TextAnalyzer.tokenize
    assert detect_sentiment(tokenize("Отличный сервис, мне понравилось")) == SENTIMENT_POSITIVE
    assert detect_sentiment(tokenize("Ужасная доставка и плохой товар")) == SENTIMENT_NEGATIVE
    assert detect_sentiment(tokenize("Мне не очень понравилось")) == SENTIMENT_NEGATIVE
    assert detect_sentiment(tokenize("Радио отличается от телевизора")) == SENTIMENT_NEUTRAL


def test_empty_input_and_edge_cases(analyzer):
    for text in ("", "   \n ", "123 456 !!! ..."):
        with pytest.raises(EmptyTextError):
            analyzer.analyze(text)

    only_tags = analyzer.analyze("#sale #new")
    assert only_tags.word_count == 0
    assert only_tags.water_percent == 0
    assert only_tags.frequencies == []
    assert only_tags.readability_label == "нет данных"


def test_highlight_spans_point_to_original_text(analyzer):
    text = "🔥 Это #хит и @user в сети"

    spans = analyzer.highlight_spans(text)

    assert [(text[start:end], tag) for start, end, tag in spans] == [
        ("Это", "stopword"), ("#хит", "hashtag"), ("и", "stopword"),
        ("@user", "mention"), ("в", "stopword"),
    ]


def test_export_txt_and_csv(analyzer, tmp_path):
    result = analyzer.analyze("Кот кот пёс #дом @anna")

    txt = export_report(tmp_path / "report.txt", result, "VK")
    table = export_report(tmp_path / "report.csv", result, "=VK")

    content = txt.read_text(encoding="utf-8-sig")
    assert "ЧАСТОТНЫЙ АНАЛИЗ" in content and "#дом" in content
    assert table.read_bytes().startswith(b"\xef\xbb\xbf")
    with table.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.reader(stream, delimiter=";"))
    assert ["1", "кот", "2", "66,67"] in rows
    assert ["Источник", "'=VK"] in rows  # защита от формул Excel
    with pytest.raises(ValueError):
        export_report(tmp_path / "report.xml", result, "VK")
