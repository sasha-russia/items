import os
from types import SimpleNamespace

from PIL import Image
from io import BytesIO

from app.services.closing import LineState, close_problems, quorum_holds, suggest_qualification
from app.services.images import compress_image
from app.services.lookup import extract_code
from app.services.numbers import bump_sequence, format_number
from app.services.words import ru_qty


def test_number_format_and_bump():
    assert format_number("МБ", 1, 5) == "МБ-00001"
    category = SimpleNamespace(code="ПК", next_seq=1)
    bump_sequence(category, "ПК-00012")
    assert category.next_seq == 13
    bump_sequence(category, "МБ-00099")
    assert category.next_seq == 13


def test_quorum_one_fifth_is_invalid():
    assert quorum_holds(5, 5)
    assert not quorum_holds(4, 5)
    assert quorum_holds(5, 6)
    assert not quorum_holds(0, 0)


def test_scan_code_from_sticker_url():
    assert extract_code("  000123  ") == "000123"
    assert extract_code("https://items.a-platonov.ru/a/abc") == "abc"
    assert extract_code("https://items.a-platonov.ru/scan?code=МБ-00001") == "МБ-00001"


def test_quantity_in_words():
    assert ru_qty(0) == "ноль штук"
    assert ru_qty(1) == "одна штука"
    assert ru_qty(2) == "две штуки"
    assert ru_qty(5) == "пять штук"
    assert ru_qty(11) == "одиннадцать штук"
    assert ru_qty(21) == "двадцать одна штука"
    assert ru_qty(22) == "двадцать две штуки"
    assert ru_qty(1000) == "одна тысяча штук"


def test_photo_is_compressed_jpeg_within_edge():
    raw = os.urandom(2400 * 1800 * 3)
    source = BytesIO()
    Image.frombytes("RGB", (2400, 1800), raw).save(source, format="PNG")
    jpeg, width, height = compress_image(source.getvalue(), max_edge=1600, quality=95)
    assert jpeg[:2] == b"\xff\xd8"
    assert max(width, height) <= 1600
    assert len(jpeg) < len(source.getvalue())


def test_close_blocks_absent_fifth_and_missing_receipts():
    line = LineState(
        asset_name="Стол",
        mol_id=3,
        mol_name="Иванова",
        book_qty=1,
        actual_qty=1,
        condition="ok",
        qualification=None,
        valuation_basis=None,
        valuation_amount=None,
        recovery=None,
    )
    problems = close_problems(
        present=4,
        total=5,
        has_chair=True,
        lines=[line],
        receipts=set(),
        head_name="",
        head_approved=False,
    )
    text = " ".join(problems)
    assert "пятая" in text
    assert "Иванова" in text
    assert "п. 9" in text
    assert suggest_qualification(1, 0, "ok") == "shortage"
    assert suggest_qualification(1, 1, "damaged") is None
    assert suggest_qualification(0, 1, "ok") == "surplus"


def test_import_finds_header_below_report_title():
    from app.services.importers import _map_table, _qty

    table = [
        ["Ведомость основных средств", None, None],
        ["Учреждение: Школа", None, None],
        [None, None, None],
        ["№ п/п", "Инвентарный №", "Наименование основного средства", "Кол-во"],
        [1, "0101340001", "Стол ученический", 12],
        [2, "0101340002", "Проектор", None],
        ["Итого", None, None, 13],
    ]
    rows = _map_table(table)
    assert len(rows) == 2
    assert rows[0]["old_number"] == "0101340001"
    assert rows[0]["name"] == "Стол ученический"
    assert _qty(rows[0]["quantity"]) == 12
    assert _qty(rows[1].get("quantity")) == 1


def test_number_core_ignores_zeros_and_tails():
    from app.services.lookup import number_core

    assert number_core("00000303 (1)") == "303"
    assert number_core("00000342 М077НМ") == "342"
    assert number_core("000101340400242.") == "101340400242"
    assert number_core("без номера") is None


def test_header_with_units_is_recognised():
    from app.services.importers import _field

    assert _field("Балансовая стоимость, руб.") == "book_value"
    assert _field("Дата принятия к учёту") == "acquired_on"
    assert _field("Износ, %") is None
    assert _field("№") is None


def test_fuzzy_handwritten_numbers():
    from app.services.fuzzy import normalize, rank

    assert normalize("0101З4О0242") == "1013400242"
    assert normalize("00000303 (1)") == "303"
    numbers = {
        "a": "000101340400242",
        "b": "000101340400243",
        "c": "00000303 (1)",
        "d": "0101360201",
    }
    assert rank("I0I34O4OO242", numbers)[0].key == "a"  # буквы вместо цифр
    assert rank("1013404002?2", numbers)[0].key == "a"  # «?» вместо неразборчивого
    assert rank("0242", numbers)[0].key == "a"  # только последние цифры
    assert rank("101340400245", numbers)[0].key in {"a", "b"}  # одна ошибка
    assert rank("12", numbers) == []
