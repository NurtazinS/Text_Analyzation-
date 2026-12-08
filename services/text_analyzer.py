"""Алгоритм 2: токенизация и частотный анализ.

Алгоритм 3: хэштеги, упоминания, «водность», читаемость, время чтения, тональность.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Iterable

import config

TOKEN_RE = re.compile(r"[a-zA-Zа-яёА-ЯЁ]+")
URL_RE = re.compile(
    r"(?:https?://|www\.)[^\s<>]*[^\s<>.,!?;:)\]»\"'…]", re.IGNORECASE
)
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
HASHTAG_RE = re.compile(r"(?<![\w#&/])#(\w*[^\W\d_]\w*)")
MENTION_RE = re.compile(r"(?<![\w@./])@(\w+(?:\.\w+)*)")
# Конец предложения: знак препинания, пустая строка либо перенос перед
# заглавной буквой, цифрой или маркером списка (в постах точку часто не ставят).
SENTENCE_SPLIT_RE = re.compile(
    r"[.!?…]+(?=\s|$|[\"»)\]])|\n\s*\n|\n(?=\s*[A-ZА-ЯЁ0-9•\-—–*])"
)

SENTIMENT_POSITIVE = "Позитивная"
SENTIMENT_NEUTRAL = "Нейтральная"
SENTIMENT_NEGATIVE = "Негативная"

# Точные словоформы.
POSITIVE_WORDS = frozenset(
    "хорошо хороший хорошая хорошее хорошие супер класс круто крутой крутая рад рада "
    "рады люблю обожаю лучший лучшая лучшее лучшие спасибо благодарю победа успех ура "
    "good great excellent amazing awesome love loved like liked best happy nice cool "
    "perfect wonderful thanks".split()
)
NEGATIVE_WORDS = frozenset(
    "плохо плохой плохая плохое плохие хуже худший худшая худшее злой злая зло обман "
    "жаль боль беда отстой фу bad worse worst terrible awful hate hated sad angry poor "
    "horrible disappointed disappointing fail failed problem".split()
)
# Основы слов, чтобы учитывать разные окончания русского языка.
POSITIVE_STEMS = (
    "отличн", "прекрасн", "замечательн", "великолепн", "восхитительн", "потрясающ",
    "шикарн", "классн", "понрав", "нравит", "нравят", "радост", "счаст", "любим",
    "удачн", "успешн", "полезн", "удобн", "вдохновл", "приятн", "доволь",
)
NEGATIVE_STEMS = (
    "ужасн", "отвратительн", "кошмар", "разочаров", "ненавиж", "ненавид", "бесит",
    "раздража", "грустн", "печальн", "провал", "проблем", "неудач", "неудобн",
    "бесполезн", "несчаст", "недоволь", "обидн", "сломал",
)
NEGATIONS = frozenset({"не", "нет", "ни", "not", "no", "never"})
INTENSIFIERS = frozenset({"очень", "так", "слишком", "very", "so", "too"})

RU_VOWELS = "аеёиоуыэюя"


class EmptyTextError(ValueError):
    """Текст пуст или не содержит ничего, что можно проанализировать."""


@dataclass
class WordFrequency:
    """Частота одного значимого слова."""

    word: str
    count: int
    relative_freq: float  # доля среди значимых слов, %


@dataclass
class AnalysisResult:
    """Результат полного анализа текста."""

    word_count: int
    unique_words: int
    char_count: int
    sentence_count: int
    water_percent: float
    readability_score: float
    sentiment_label: str
    frequencies: list[WordFrequency] = field(default_factory=list)
    hashtags: list[tuple[str, int]] = field(default_factory=list)
    mentions: list[tuple[str, int]] = field(default_factory=list)

    @property
    def reading_time_min(self) -> float:
        return self.word_count / config.READING_SPEED_WPM

    @property
    def reading_time_text(self) -> str:
        seconds = round(self.reading_time_min * 60)
        if self.word_count and not seconds:
            seconds = 1
        minutes, seconds = divmod(seconds, 60)
        return f"{minutes} мин {seconds:02d} сек" if minutes else f"{seconds} сек"

    @property
    def readability_label(self) -> str:
        if not self.word_count:
            return "нет данных"
        for threshold, label in (
            (80, "очень лёгкий"),
            (60, "лёгкий"),
            (40, "средний"),
            (20, "сложный"),
        ):
            if self.readability_score >= threshold:
                return label
        return "очень сложный"


def _blank(match: re.Match[str]) -> str:
    # Замена пробелами той же длины сохраняет позиции символов для подсветки.
    return " " * len(match.group())


def strip_links(text: str) -> str:
    """Скрыть ссылки и e-mail, не сдвигая остальной текст."""
    return EMAIL_RE.sub(_blank, URL_RE.sub(_blank, text))


def clean_text(text: str) -> str:
    """Скрыть ссылки, e-mail, хэштеги и упоминания перед токенизацией."""
    return MENTION_RE.sub(_blank, HASHTAG_RE.sub(_blank, strip_links(text)))


def _count_marked(pattern: re.Pattern[str], prefix: str, text: str) -> list[tuple[str, int]]:
    counter = Counter(
        prefix + match.group(1).lower() for match in pattern.finditer(strip_links(text))
    )
    return sorted(counter.items(), key=lambda item: (-item[1], item[0]))


def extract_hashtags(text: str) -> list[tuple[str, int]]:
    """Хэштеги с количеством, по убыванию частоты."""
    return _count_marked(HASHTAG_RE, "#", text)


def extract_mentions(text: str) -> list[tuple[str, int]]:
    """Упоминания пользователей с количеством, по убыванию частоты."""
    return _count_marked(MENTION_RE, "@", text)


def count_sentences(cleaned_text: str) -> int:
    """Число фрагментов-предложений, содержащих хотя бы одно слово."""
    return sum(1 for part in SENTENCE_SPLIT_RE.split(cleaned_text) if TOKEN_RE.search(part))


def count_syllables(word: str) -> int:
    """Приближённое число слогов в слове (в нижнем регистре)."""
    if re.search(r"[а-яё]", word):
        return sum(letter in RU_VOWELS for letter in word)
    groups = len(re.findall(r"[aeiouy]+", word))
    if word.endswith("e") and not word.endswith(("le", "ee")) and groups > 1:
        groups -= 1  # немая «e» на конце английского слова
    return max(groups, 1)


def readability_score(tokens: list[str], sentence_count: int) -> float:
    """Индекс Флеша от 0 до 100 (для русского языка — адаптация Оборневой)."""
    if not tokens:
        return 0.0
    cyrillic = sum(1 for token in tokens if re.search(r"[а-яё]", token))
    words_per_sentence = len(tokens) / max(sentence_count, 1)
    syllables_per_word = sum(map(count_syllables, tokens)) / len(tokens)
    if cyrillic * 2 >= len(tokens):
        score = 206.835 - 1.3 * words_per_sentence - 60.1 * syllables_per_word
    else:
        score = 206.835 - 1.015 * words_per_sentence - 84.6 * syllables_per_word
    return round(min(max(score, 0.0), 100.0), 1)


def _polarity(token: str) -> int:
    if token in NEGATIVE_WORDS or token.startswith(NEGATIVE_STEMS):
        return -1
    if token in POSITIVE_WORDS or token.startswith(POSITIVE_STEMS):
        return 1
    return 0


def detect_sentiment(tokens: list[str]) -> str:
    """Лексическая тональность по словарю с учётом отрицаний («не понравилось»)."""
    score = 0
    for index, token in enumerate(tokens):
        value = _polarity(token)
        if not value:
            continue
        previous = index - 1
        if previous >= 0 and tokens[previous] in INTENSIFIERS:
            previous -= 1  # «не очень хорошо»
        if previous >= 0 and tokens[previous] in NEGATIONS:
            value = -value
        score += value
    if score > 0:
        return SENTIMENT_POSITIVE
    if score < 0:
        return SENTIMENT_NEGATIVE
    return SENTIMENT_NEUTRAL


class TextAnalyzer:
    """Анализатор с заданным множеством стоп-слов."""

    def __init__(self, stop_words: Iterable[str] = ()) -> None:
        self.stop_words = frozenset(word.lower() for word in stop_words)

    @staticmethod
    def tokenize(text: str) -> list[str]:
        """Слова текста в нижнем регистре без ссылок, хэштегов и упоминаний."""
        return [token.lower() for token in TOKEN_RE.findall(clean_text(text))]

    def build_frequencies(
        self, tokens: list[str], filter_stop_words: bool = True
    ) -> list[WordFrequency]:
        """Алгоритм 2: отфильтровать, посчитать и отсортировать слова."""
        significant = [
            token
            for token in tokens
            if len(token) > 1 and not (filter_stop_words and token in self.stop_words)
        ]
        total = len(significant)
        ordered = sorted(Counter(significant).items(), key=lambda item: (-item[1], item[0]))
        return [
            WordFrequency(word, count, round(count / total * 100, 2))
            for word, count in ordered
        ]

    def analyze(self, text: str, filter_stop_words: bool = True) -> AnalysisResult:
        """Выполнить полный анализ текста.

        :raises EmptyTextError: нет ни слов, ни хэштегов, ни упоминаний.
        """
        if not text or not text.strip():
            raise EmptyTextError("Введите или загрузите текст для анализа.")

        tokens = self.tokenize(text)
        hashtags = extract_hashtags(text)
        mentions = extract_mentions(text)
        if not tokens and not hashtags and not mentions:
            raise EmptyTextError("В тексте не найдено ни одного слова.")

        sentences = count_sentences(clean_text(text))
        stop_count = sum(1 for token in tokens if token in self.stop_words)
        return AnalysisResult(
            word_count=len(tokens),
            unique_words=len(set(tokens)),
            char_count=len(text),
            sentence_count=sentences,
            water_percent=round(stop_count / len(tokens) * 100, 1) if tokens else 0.0,
            readability_score=readability_score(tokens, sentences),
            sentiment_label=detect_sentiment(tokens),
            frequencies=self.build_frequencies(tokens, filter_stop_words),
            hashtags=hashtags,
            mentions=mentions,
        )

    def highlight_spans(self, text: str) -> list[tuple[int, int, str]]:
        """Отрезки для подсветки: (начало, конец, тип), по порядку в тексте."""
        without_links = strip_links(text)
        spans = [(m.start(), m.end(), "hashtag") for m in HASHTAG_RE.finditer(without_links)]
        spans += [(m.start(), m.end(), "mention") for m in MENTION_RE.finditer(without_links)]
        spans += [
            (m.start(), m.end(), "stopword")
            for m in TOKEN_RE.finditer(clean_text(text))
            if m.group().lower() in self.stop_words
        ]
        return sorted(spans)
