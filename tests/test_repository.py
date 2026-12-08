"""Тесты работы с SQLite на базе в оперативной памяти."""

import pytest

from database.db_manager import DatabaseManager
from database.repository import GUEST, Repository
from services.text_analyzer import TextAnalyzer


@pytest.fixture
def db():
    manager = DatabaseManager(":memory:")
    manager.initialize()
    yield manager
    manager.close()


@pytest.fixture
def repo(db):
    return Repository(db)


@pytest.fixture
def users(repo):
    return (
        repo.authenticate("admin", "admin123"),
        repo.authenticate("student", "student123"),
    )


def _save(repo, user, text, source="VK"):
    result = TextAnalyzer(repo.get_stop_words()).analyze(text)
    return repo.save_analysis(user, source, text, result)


def test_initial_data_and_authentication(db, repo, users):
    admin, student = users
    assert (admin.role, student.role) == ("admin", "analyst")
    assert repo.authenticate("admin", "wrong") is None
    assert repo.authenticate("' OR 1=1 --", "x") is None
    assert len(repo.get_stop_words()) >= 60
    hashes = [row[0] for row in db.connection.execute("SELECT password_hash FROM users")]
    assert not {"admin123", "student123"} & set(hashes)  # пароли не хранятся открыто
    assert all(len(value) == 97 and value[32] == "$" for value in hashes)

    db.initialize()  # повторный запуск не дублирует данные
    assert db.connection.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 2


def test_save_and_read_analysis(repo, users):
    _, student = users
    analysis_id = _save(repo, student, "Кофе, кофе и чай #утро @barista")

    stored = repo.get_analysis(analysis_id, student)

    assert stored.source_name == "VK"
    assert stored.result.word_count == 4
    assert stored.result.frequencies[0].word == "кофе"
    assert stored.result.hashtags == [("#утро", 1)]
    assert stored.result.mentions == [("@barista", 1)]


def test_search_by_substring_and_source(repo, users):
    _, student = users
    first = _save(repo, student, "Ёлка на ПЛОЩАДИ", "VK")
    second = _save(repo, student, "Прогулка по парку", "Telegram")

    assert [r["id"] for r in repo.search_analyses(student, "площади")] == [first]
    assert [r["id"] for r in repo.search_analyses(student, "ёЛКА")] == [first]
    assert [r["id"] for r in repo.search_analyses(student, source="Telegram")] == [second]
    assert repo.search_analyses(student, "площади", "Telegram") == []
    assert repo.search_analyses(student, "%") == []
    assert repo.list_sources(student) == ["Telegram", "VK"]


def test_visibility_depends_on_role(repo, users):
    admin, student = users
    admin_id = _save(repo, admin, "Запись администратора")
    _save(repo, student, "Запись студента")

    assert len(repo.search_analyses(admin)) == 2
    assert len(repo.search_analyses(student)) == 1
    assert repo.get_analysis(admin_id, student) is None
    assert repo.search_analyses(GUEST) == []
    with pytest.raises(PermissionError):
        _save(repo, GUEST, "Текст гостя")


def test_delete_cascades_and_checks_owner(db, repo, users):
    admin, student = users
    admin_id = _save(repo, admin, "Новости дня #news")

    assert repo.delete_analysis(admin_id, student) is False
    assert repo.delete_analysis(admin_id, admin) is True
    for table in ("analyses", "word_frequencies", "hashtags"):
        assert db.connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] == 0


def test_stop_word_management(repo, users):
    admin, student = users
    for user in (student, GUEST):
        with pytest.raises(PermissionError):
            repo.add_stop_word("тест", "ru", user)

    word_id = repo.add_stop_word("  Типа ", "ru", admin)
    assert "типа" in repo.get_stop_words()
    with pytest.raises(ValueError, match="уже есть"):
        repo.add_stop_word("типа", "ru", admin)
    for word, language in (("", "ru"), ("два слова", "ru"), ("word", "ru"), ("ok", "de")):
        with pytest.raises(ValueError):
            repo.add_stop_word(word, language, admin)

    assert repo.delete_stop_word(word_id, admin) is True
    assert "типа" not in repo.get_stop_words()
