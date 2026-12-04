from datetime import date
from io import BytesIO

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Cm, Pt
from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, Border, Side
from openpyxl.worksheet.pagebreak import Break

from app.domain import (
    ACCOUNT_KINDS,
    CONDITIONS,
    QUALIFICATIONS,
    REASONS,
    RECOVERY,
    VALUATION_BASES,
)
from app.services.words import ru_qty

_THIN = Border(
    left=Side(style="thin", color="BFCBD6"),
    right=Side(style="thin", color="BFCBD6"),
    top=Side(style="thin", color="BFCBD6"),
    bottom=Side(style="thin", color="BFCBD6"),
)
_XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
_DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def _day(value: date | None) -> str:
    return value.strftime("%d.%m.%Y") if value else ""


def _text(paragraph, text: str, *, bold: bool = False, size: int = 12, center: bool = False) -> None:
    if center:
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = paragraph.add_run(text)
    run.bold = bold
    run.font.name = "Times New Roman"
    run.font.size = Pt(size)
    run._element.rPr.rFonts.set(qn("w:hAnsi"), "Times New Roman")
    run._element.rPr.rFonts.set(qn("w:cs"), "Times New Roman")


def _doc() -> Document:
    document = Document()
    section = document.sections[0]
    section.top_margin = Cm(1.8)
    section.bottom_margin = Cm(1.8)
    section.left_margin = Cm(2)
    section.right_margin = Cm(1.5)
    return document


def _save_docx(document: Document) -> bytes:
    buffer = BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def _save_xlsx(book: Workbook) -> bytes:
    buffer = BytesIO()
    book.save(buffer)
    return buffer.getvalue()


def _line_kind(line) -> str | None:
    from app.services.closing import LineState, effective_qualification

    asset = line.asset
    state = LineState(
        asset_name=asset.name,
        mol_id=asset.mol_id,
        mol_name=asset.mol.full_name if asset.mol else None,
        book_qty=line.book_qty,
        actual_qty=line.actual_qty,
        condition=line.condition,
        qualification=line.qualification,
        valuation_basis=line.valuation_basis,
        valuation_amount=None if line.valuation_amount is None else str(line.valuation_amount),
        recovery=line.recovery,
    )
    return effective_qualification(state)


def build_1c(campaign, lines: list) -> tuple[bytes, str, str]:
    book = Workbook()
    sheet = book.active
    sheet.title = "ОсновныеСредства"
    headers = [
        "НовыйИнвентарныйНомер",
        "СтарыйИнвентарныйНомер",
        "Наименование",
        "КатегорияКод",
        "Категория",
        "ДатаПринятияКУчету",
        "ПервоначальнаяСтоимость",
        "БалансоваяСтоимость",
        "ОстаточнаяСтоимость",
        "СчетУчета",
        "ВидУчета",
        "МОЛ",
        "Местонахождение",
        "КоличествоПоУчету",
        "КоличествоФактическое",
        "Состояние",
        "Результат",
        "ОценкаИзлишка",
        "ОснованиеОценки",
        "ОтнесениеСтоимости",
        "Списан",
    ]
    sheet.append(headers)
    for cell in sheet[1]:
        cell.font = Font(bold=True)
    for line in lines:
        asset = line.asset
        kind = _line_kind(line)
        sheet.append(
            [
                asset.new_number,
                asset.old_number,
                asset.name,
                asset.category.code if asset.category else None,
                asset.category.name if asset.category else None,
                _day(asset.acquired_on),
                float(asset.initial_cost) if asset.initial_cost is not None else None,
                float(asset.book_value) if asset.book_value is not None else None,
                float(asset.residual_value) if asset.residual_value is not None else None,
                asset.account_code,
                ACCOUNT_KINDS.get(asset.account_kind, asset.account_kind),
                asset.mol.full_name if asset.mol else None,
                asset.location.name if asset.location else None,
                line.book_qty,
                line.actual_qty,
                CONDITIONS.get(line.condition or "", ""),
                QUALIFICATIONS.get(kind or "", ""),
                float(line.valuation_amount) if line.valuation_amount is not None else None,
                VALUATION_BASES.get(line.valuation_basis or "", ""),
                RECOVERY.get(line.recovery or "", ""),
                "да" if asset.retired else "нет",
            ]
        )
    for column in sheet.columns:
        sheet.column_dimensions[column[0].column_letter].width = 22
    sheet.auto_filter.ref = sheet.dimensions
    sheet.freeze_panes = "A2"
    sheet.page_setup.orientation = "landscape"
    sheet.page_setup.paperSize = sheet.PAPERSIZE_A4
    sheet.page_setup.fitToPage = True
    sheet.page_setup.fitToWidth = 1
    sheet.page_setup.fitToHeight = 0

    note = book.create_sheet("Как загружать")
    note["A1"] = "Таблица для бухгалтерии, не готовая обработка 1С."
    note["A2"] = (
        "В 1С сопоставьте колонки через загрузку из табличного документа "
        "в справочник основных средств и в документ по результатам инвентаризации. "
        "Проводки система не формирует."
    )
    note["A3"] = (
        f"Инвентаризация № {campaign.id} по состоянию на {_day(campaign.as_of_date)}. "
        "Остаточная стоимость перенесена как есть, без расчёта амортизации."
    )
    note.column_dimensions["A"].width = 120
    for row in note.iter_rows(min_row=1, max_row=3, max_col=1):
        row[0].alignment = Alignment(wrap_text=True)
    return _save_xlsx(book), f"os-1c-{campaign.id}.xlsx", _XLSX


def _write_opis_sheet(book: Workbook, title: str, campaign, lines: list) -> None:
    sheet = book.create_sheet(title)
    sheet.page_setup.orientation = "landscape"
    sheet.page_setup.paperSize = sheet.PAPERSIZE_A4
    sheet.page_setup.fitToPage = True
    sheet.page_setup.fitToWidth = 1
    sheet.page_setup.fitToHeight = 0
    sheet.oddHeader.left.text = f"Инвентаризация на {_day(campaign.as_of_date)}"
    headers = [
        "№",
        "Новый номер",
        "Старый номер",
        "Наименование",
        "Место",
        "МОЛ",
        "По учёту",
        "Фактически",
        "Состояние",
        "Остаточная",
        "Примечание",
    ]
    sheet.append(headers)
    for cell in sheet[1]:
        cell.font = Font(bold=True)
        cell.border = _THIN
        cell.alignment = Alignment(wrap_text=True, vertical="center")
    if not lines:
        sheet.append(["—", "Объектов этого вида нет", "", "", "", "", "", "", "", "", ""])
    page_actual = 0
    page_rows = 0
    for index, line in enumerate(lines, start=1):
        asset = line.asset
        actual = line.actual_qty
        sheet.append(
            [
                index,
                asset.new_number or "",
                asset.old_number or "",
                asset.name,
                asset.location.name if asset.location else "",
                asset.mol.full_name if asset.mol else "",
                line.book_qty,
                "" if actual is None else actual,
                CONDITIONS.get(line.condition or "", ""),
                float(asset.residual_value) if asset.residual_value is not None else None,
                line.comment or asset.note or "",
            ]
        )
        for cell in sheet[sheet.max_row]:
            cell.border = _THIN
            cell.alignment = Alignment(wrap_text=True, vertical="top")
        page_rows += 1
        page_actual += actual or 0
        if page_rows == 20 and index != len(lines):
            sheet.append(["", f"Итого по странице: номеров {ru_qty(page_rows)}, фактически {ru_qty(page_actual)}"])
            sheet.row_breaks.append(Break(id=sheet.max_row))
            page_actual = 0
            page_rows = 0
    total_actual = sum(line.actual_qty or 0 for line in lines)
    sheet.append(["", f"Всего по описи: номеров {ru_qty(len(lines))}, фактически {ru_qty(total_actual)}"])
    sheet.append(["", "Цены, таксировку и подсчёт итогов проверил: _____________"])
    sheet.append(
        [
            "",
            "МОЛ: фактическое наличие проверено в моём присутствии, претензий к комиссии не имею, "
            "активы принимаю для хранения и использования. Подпись _____________",
        ]
    )
    sheet.append(["", "На бумажном экземпляре пустые строки прочеркните (п. 33 ФСБУ 28/2023)."])
    widths = [5, 16, 16, 36, 18, 24, 12, 14, 16, 14, 28]
    for index, width in enumerate(widths, start=1):
        sheet.column_dimensions[chr(64 + index)].width = width
    sheet.freeze_panes = "A2"
    sheet.print_title_rows = "1:1"
    sheet.page_setup.horizontalCentered = True


def build_opis(campaign, lines: list) -> tuple[bytes, str, str]:
    book = Workbook()
    default = book.active
    book.remove(default)
    groups = {
        "Баланс": [line for line in lines if line.asset.account_kind == "balance"],
        "Забаланс": [line for line in lines if line.asset.account_kind == "off_balance"],
        "НеУчтено": [line for line in lines if line.asset.account_kind == "unaccounted"],
    }
    for title, group in groups.items():
        _write_opis_sheet(book, title, campaign, group)
    return _save_xlsx(book), f"opis-{campaign.id}.xlsx", _XLSX


def build_variance(campaign, lines: list) -> tuple[bytes, str, str]:
    book = Workbook()
    sheet = book.active
    sheet.title = "Сличительная"
    sheet.append(
        [
            "Номер",
            "Наименование",
            "МОЛ",
            "По учёту",
            "Фактически",
            "Результат",
            "Оценка",
            "Основание",
            "Куда отнести",
            "Остаточная",
        ]
    )
    for cell in sheet[1]:
        cell.font = Font(bold=True)
    found = 0
    for line in lines:
        kind = _line_kind(line)
        if kind in {None, "match"}:
            continue
        found += 1
        asset = line.asset
        sheet.append(
            [
                asset.new_number or asset.old_number,
                asset.name,
                asset.mol.full_name if asset.mol else "",
                line.book_qty,
                line.actual_qty,
                QUALIFICATIONS.get(kind, kind),
                float(line.valuation_amount) if line.valuation_amount is not None else None,
                VALUATION_BASES.get(line.valuation_basis or "", ""),
                RECOVERY.get(line.recovery or "", ""),
                float(asset.residual_value) if asset.residual_value is not None else None,
            ]
        )
    if found == 0:
        sheet.append(["", "Расхождений нет"])
    sheet.append(["", f"Инвентаризация по состоянию на {_day(campaign.as_of_date)}"])
    for column in sheet.columns:
        sheet.column_dimensions[column[0].column_letter].width = 24
    return _save_xlsx(book), f"slichitelnaya-{campaign.id}.xlsx", _XLSX


def _members(campaign) -> tuple[str, list[str]]:
    chair = "не назначен"
    others: list[str] = []
    for member in campaign.members:
        name = member.user.full_name
        if member.is_chair:
            chair = name
        else:
            others.append(name)
    return chair, others


def build_order_start(org, campaign) -> tuple[bytes, str, str]:
    document = _doc()
    _text(document.add_paragraph(), org.name, center=True, bold=True)
    if org.city:
        _text(document.add_paragraph(), org.city, center=True)
    _text(document.add_paragraph(), "ПРИКАЗ", center=True, bold=True, size=14)
    _text(document.add_paragraph(), "о проведении инвентаризации основных средств", center=True)
    meta = f"№ {campaign.order_number or '___'} от {_day(campaign.order_date)}"
    _text(document.add_paragraph(), meta, center=True)
    reason = REASONS.get(campaign.reason, campaign.reason)
    _text(
        document.add_paragraph(),
        "В целях сопоставления фактического наличия основных средств с данными учёта, "
        "с учётом ФСБУ 28/2023 «Инвентаризация» (приказ Минфина России от 13.01.2023 № 4н) "
        "в части, применимой к учреждению, и учётной политики,",
    )
    _text(document.add_paragraph(), "ПРИКАЗЫВАЮ:", bold=True)
    _text(
        document.add_paragraph(),
        f"1. Провести инвентаризацию основных средств по состоянию на {_day(campaign.as_of_date)} "
        f"в связи с тем, что наступил случай: {reason}.",
    )
    _text(
        document.add_paragraph(),
        f"2. Срок проведения: с {_day(campaign.start_date)} по {_day(campaign.end_date)}.",
    )
    place = campaign.location.name if campaign.location else "по всем местам нахождения"
    _text(document.add_paragraph(), f"3. Место проведения: {place}. Инвентаризация идёт по каждому МОЛ.")
    chair, others = _members(campaign)
    body = ", ".join(others) if others else "—"
    _text(
        document.add_paragraph(),
        f"4. Создать инвентаризационную комиссию. Председатель: {chair}. Члены: {body}. "
        "Материально ответственные за проверяемые объекты в комиссию не входят.",
    )
    _text(
        document.add_paragraph(),
        "5. Материально ответственным лицам присутствовать при проверке, до её начала сдать документы "
        "и подписать расписку, а по окончании — расписку о проверке в их присутствии.",
    )
    _text(
        document.add_paragraph(),
        "6. Комиссии оформить инвентаризационную опись отдельно по балансовым, забалансовым "
        "и не числившимся объектам и сличительную ведомость по расхождениям. "
        "Фактическое наличие устанавливается осмотром. Фотография допустима, когда осмотр "
        "невозможен или чрезмерно затратен.",
    )
    _text(
        document.add_paragraph(),
        "7. Результаты представить руководителю для квалификации: излишки, недостачи, "
        "возможность дальнейшего использования испорченных объектов.",
    )
    _text(document.add_paragraph(), "")
    _text(document.add_paragraph(), f"{org.director_title} _____________ / {org.director_name or '_____________'} /")
    return _save_docx(document), f"prikaz-inventarizaciya-{campaign.id}.docx", _DOCX


def build_order_results(org, campaign, lines: list) -> tuple[bytes, str, str]:
    document = _doc()
    counts = {"match": 0, "surplus": 0, "shortage": 0, "damaged_usable": 0, "damaged_unusable": 0}
    for line in lines:
        kind = _line_kind(line) or "match"
        if kind in counts:
            counts[kind] += 1
    _text(document.add_paragraph(), org.name, center=True, bold=True)
    _text(document.add_paragraph(), "ПРИКАЗ", center=True, bold=True, size=14)
    _text(document.add_paragraph(), "об утверждении результатов инвентаризации основных средств", center=True)
    _text(
        document.add_paragraph(),
        f"По инвентаризации по состоянию на {_day(campaign.as_of_date)} "
        f"(приказ № {campaign.order_number or '___'}).",
    )
    _text(document.add_paragraph(), "ПРИКАЗЫВАЮ:", bold=True)
    _text(
        document.add_paragraph(),
        "1. Утвердить квалификацию результатов: "
        f"соответствует учёту — {counts['match']}, излишки — {counts['surplus']}, "
        f"недостачи — {counts['shortage']}, испорчены и пригодны — {counts['damaged_usable']}, "
        f"испорчены и непригодны — {counts['damaged_unusable']}.",
    )
    _text(
        document.add_paragraph(),
        "2. Бухгалтерии отразить результаты в учёте на дату, по состоянию на которую "
        "проводилась инвентаризация: излишки — на доходы в оценке, указанной в сличительной "
        "ведомости; недостачи и непригодные объекты — на виновных лиц либо на расходы; "
        "по пригодным испорченным объектам — учесть обесценение по правилам учёта основных средств.",
    )
    _text(
        document.add_paragraph(),
        "3. Основание: инвентаризационная опись, сличительная ведомость и расписки МОЛ. "
        "Этот приказ фиксирует решение руководителя. Проводки оформляются в 1С.",
    )
    _text(document.add_paragraph(), "")
    approved = _day(campaign.head_approved_on)
    _text(
        document.add_paragraph(),
        f"{org.director_title} {campaign.head_name or org.director_name} _____________  {approved}",
    )
    return _save_docx(document), f"prikaz-rezultaty-{campaign.id}.docx", _DOCX
