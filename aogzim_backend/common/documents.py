"""
Documents that leave the system: the church's letterhead, and spreadsheets.

Every downloaded list or report is recorded in the audit log *before* it is
made, and carries that entry's number. A printed page can then be traced to
the moment it was produced and the person who produced it, and two copies of
"the same" report can be told apart by their reference.

PDFs are drawn with ReportLab and spreadsheets with openpyxl. Both are pure
Python, so they install on shared hosting with nothing to compile.
"""

import io
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from django.utils import timezone

TEAL = "#233E4D"
ORANGE = "#FE862A"
INK = "#1F2933"
MUTED = "#5B6770"
RULE = "#D5DDE3"
ZEBRA = "#F3F6F8"

CHURCH = "Assemblies of God Zimbabwe"
SEAL = Path(__file__).resolve().parent / "assets" / "seal.png"


def reference_for(event, kind, entry):
    """`NYC26/TR/000123` — the event, the kind of document, its audit entry."""
    code = (getattr(event, "code", "") or f"EV{getattr(event, 'pk', '')}").upper()
    seq = getattr(entry, "seq", None) or 0
    return f"{code}/{kind}/{seq:06d}"


def local(moment):
    if moment is None:
        return ""
    if isinstance(moment, datetime):
        return timezone.localtime(moment).strftime("%d %b %Y %H:%M")
    if isinstance(moment, date):
        return moment.strftime("%d %b %Y")
    return str(moment)


def amount(value):
    return f"{Decimal(value or 0):,.2f}"


def event_dates(event):
    if event.starts_on and event.ends_on and event.ends_on != event.starts_on:
        return f"{local(event.starts_on)} – {local(event.ends_on)}"
    return local(event.starts_on)


CONTENT_TYPES = {
    "pdf": "application/pdf",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}


class NotRecorded(Exception):
    """The audit log could not take the entry, so the document is not made."""


def record_download(*, action, summary, request, event, changes):
    """
    Writes the audit entry a document will carry, first.

    A list of people's names and phone numbers, or a statement of the church's
    money, leaves the system only when the system can say so. If the entry
    cannot be written, the download is refused rather than made untraceable.
    """
    from audit.record import record

    entry = record(action, summary, request=request, event=event, changes=changes)
    if entry is None:
        raise NotRecorded()
    return entry


def respond(content, filename, fmt):
    from django.http import HttpResponse

    response = HttpResponse(content, content_type=CONTENT_TYPES[fmt])
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    response["Cache-Control"] = "no-store"
    return response


def refused_unrecorded():
    from rest_framework import status
    from rest_framework.response import Response

    return Response(
        {
            "detail": (
                "The download could not be recorded in the audit log, so it was not made. "
                "Try again in a moment; if it keeps happening, tell the system administrator."
            ),
            "code": "not_recorded",
        },
        status=status.HTTP_503_SERVICE_UNAVAILABLE,
    )


# ----------------------------------------------------------------------- PDF --


def pdf(*, title, event, reference, entry, user, build, landscape_pages=False):
    """
    A document on the church's letterhead. `build(kit)` returns the flowables
    for the body; `kit` carries the styles and helpers so every document looks
    like the same organisation wrote it.
    """
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.units import mm
    from reportlab.pdfgen import canvas as rl_canvas
    from reportlab.platypus import SimpleDocTemplate

    pagesize = landscape(A4) if landscape_pages else A4
    width, height = pagesize
    produced = timezone.now()
    who = (user.get_full_name() if user else "") or getattr(user, "email", "") or "System"
    footer = (
        f"Ref. {reference}  ·  Produced by {who}, {local(produced)}  ·  "
        f"Audit log entry #{getattr(entry, 'seq', '—')}"
    )

    class NumberedCanvas(rl_canvas.Canvas):
        """Draws the letterhead once the page count is known, for "page 2 of 5"."""

        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self._pages = []

        def showPage(self):
            self._pages.append(dict(self.__dict__))
            self._startPage()

        def save(self):
            total = len(self._pages)
            for state in self._pages:
                self.__dict__.update(state)
                self._letterhead(total)
                super().showPage()
            super().save()

        def _letterhead(self, total):
            top = height - 14 * mm
            if SEAL.exists():
                self.drawImage(
                    str(SEAL), 15 * mm, top - 17 * mm, 18 * mm, 18 * mm, mask="auto"
                )
            self.setFillColor(colors.HexColor(TEAL))
            self.setFont("Helvetica-Bold", 15)
            self.drawString(37 * mm, top - 6 * mm, CHURCH.upper())
            self.setFont("Helvetica", 8.5)
            self.setFillColor(colors.HexColor(MUTED))
            self.drawString(37 * mm, top - 11 * mm, "Mashava Ultra  ·  Events and registration")
            self.drawString(37 * mm, top - 15 * mm, "events.aogzim.org.zw")

            self.setFillColor(colors.HexColor(INK))
            self.setFont("Helvetica-Bold", 11)
            self.drawRightString(width - 15 * mm, top - 6 * mm, title)
            self.setFont("Helvetica", 8.5)
            self.setFillColor(colors.HexColor(MUTED))
            self.drawRightString(width - 15 * mm, top - 11 * mm, event.name[:80])
            self.drawRightString(width - 15 * mm, top - 15 * mm, f"Ref. {reference}")

            self.setStrokeColor(colors.HexColor(ORANGE))
            self.setLineWidth(1.6)
            self.line(15 * mm, top - 20 * mm, width - 15 * mm, top - 20 * mm)
            self.setStrokeColor(colors.HexColor(TEAL))
            self.setLineWidth(0.5)
            self.line(15 * mm, top - 21.2 * mm, width - 15 * mm, top - 21.2 * mm)

            self.setStrokeColor(colors.HexColor(RULE))
            self.setLineWidth(0.5)
            self.line(15 * mm, 14 * mm, width - 15 * mm, 14 * mm)
            self.setFont("Helvetica", 7.5)
            self.setFillColor(colors.HexColor(MUTED))
            self.drawString(15 * mm, 9.5 * mm, footer)
            self.drawRightString(
                width - 15 * mm, 9.5 * mm, f"Page {self._pageNumber} of {total}"
            )

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=pagesize,
        leftMargin=15 * mm,
        rightMargin=15 * mm,
        topMargin=42 * mm,
        bottomMargin=20 * mm,
        title=f"{title} — {event.name}",
        author=f"{CHURCH} · {who}",
        subject=reference,
        creator="Mashava Ultra",
    )
    doc.build(build(Kit(doc.width)), canvasmaker=NumberedCanvas)
    return buffer.getvalue()


class Kit:
    """Styles and table helpers shared by every document."""

    def __init__(self, width):
        from reportlab.lib import colors
        from reportlab.lib.enums import TA_RIGHT
        from reportlab.lib.styles import ParagraphStyle

        self.width = width
        self.colors = colors
        base = ParagraphStyle("base", fontName="Helvetica", fontSize=9, leading=12,
                              textColor=colors.HexColor(INK))
        self.body = base
        self.small = ParagraphStyle("small", parent=base, fontSize=8, leading=10,
                                    textColor=colors.HexColor(MUTED))
        self.cell = ParagraphStyle("cell", parent=base, fontSize=8, leading=10)
        self.cell_right = ParagraphStyle("cellr", parent=self.cell, alignment=TA_RIGHT)
        self.heading = ParagraphStyle("h", parent=base, fontName="Helvetica-Bold",
                                      fontSize=11, leading=14, spaceBefore=10, spaceAfter=5,
                                      textColor=colors.HexColor(TEAL))
        self.title = ParagraphStyle("t", parent=base, fontName="Helvetica-Bold",
                                    fontSize=16, leading=20, spaceAfter=2,
                                    textColor=colors.HexColor(INK))

    def p(self, text, style=None):
        from reportlab.platypus import Paragraph
        from xml.sax.saxutils import escape

        return Paragraph(escape(str(text)), style or self.body)

    def raw(self, markup, style=None):
        """A paragraph whose markup the caller wrote, not data."""
        from reportlab.platypus import Paragraph

        return Paragraph(markup, style or self.body)

    def two_lines(self, first, second):
        """A cell with a second, quieter line: a name and its phone number."""
        from xml.sax.saxutils import escape

        return self.raw(
            f"{escape(str(first))}<br/><font color='{MUTED}'>{escape(str(second))}</font>",
            self.cell,
        )

    def space(self, points=6):
        from reportlab.platypus import Spacer

        return Spacer(1, points)

    def table(self, header, rows, widths, numeric=(), total_row=False):
        """
        A ruled table. `widths` are fractions of the page width; `numeric`
        the column indexes to right-align.
        """
        from reportlab.platypus import Table, TableStyle

        colors = self.colors
        data = [[self.raw(f"<b>{h}</b>", self.cell_right if i in numeric else self.cell)
                 for i, h in enumerate(header)]]
        for row in rows:
            data.append([
                cell if hasattr(cell, "wrap") else
                self.p(cell, self.cell_right if i in numeric else self.cell)
                for i, cell in enumerate(row)
            ])
        table = Table(data, colWidths=[self.width * w for w in widths], repeatRows=1)
        style = [
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E7EEF2")),
            ("LINEBELOW", (0, 0), (-1, 0), 0.8, colors.HexColor(TEAL)),
            ("LINEBELOW", (0, 1), (-1, -1), 0.25, colors.HexColor(RULE)),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 3),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ]
        for index in range(2, len(data), 2):
            style.append(("BACKGROUND", (0, index), (-1, index), colors.HexColor(ZEBRA)))
        if total_row and len(data) > 1:
            style += [
                ("LINEABOVE", (0, -1), (-1, -1), 0.8, colors.HexColor(TEAL)),
                ("BACKGROUND", (0, -1), (-1, -1), colors.white),
            ]
        table.setStyle(TableStyle(style))
        return table

    def signatures(self, *roles):
        """Lines to sign on, for a printed copy that is presented and filed."""
        from reportlab.platypus import Table, TableStyle

        colors = self.colors
        cells = []
        for role in roles:
            cells.append([
                self.p(" "),
                self.raw(f"{role}<br/><font size=7 color='{MUTED}'>Name, signature and date</font>",
                         self.small),
            ])
        table = Table(
            [[c[0] for c in cells], [c[1] for c in cells]],
            colWidths=[self.width / len(roles)] * len(roles),
            rowHeights=[22, None],
        )
        table.setStyle(TableStyle([
            ("LINEBELOW", (0, 0), (-1, 0), 0.6, colors.HexColor(INK)),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ("RIGHTPADDING", (0, 0), (-1, -1), 14),
        ]))
        return table


# ---------------------------------------------------------------- spreadsheet --


def spreadsheet(*, title, event, reference, entry, user, columns, rows, sheet="List"):
    """
    One sheet: a heading block saying what this is and where it came from,
    then the table. `columns` is [(heading, width)].
    """
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    book = Workbook()
    ws = book.active
    ws.title = sheet[:31]
    who = (user.get_full_name() if user else "") or "System"

    ws["A1"] = CHURCH
    ws["A1"].font = Font(bold=True, size=14, color=TEAL[1:])
    ws["A2"] = f"{title} — {event.name}"
    ws["A2"].font = Font(bold=True, size=11)
    ws["A3"] = (
        f"Ref. {reference} · produced by {who}, {local(timezone.now())} · "
        f"audit log entry #{getattr(entry, 'seq', '—')}"
    )
    ws["A3"].font = Font(size=9, color=MUTED[1:])

    header_row = 5
    fill = PatternFill("solid", fgColor=TEAL[1:])
    edge = Border(bottom=Side(style="thin", color=ORANGE[1:]))
    for index, (heading, width) in enumerate(columns, start=1):
        cell = ws.cell(row=header_row, column=index, value=heading)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = fill
        cell.border = edge
        cell.alignment = Alignment(vertical="center")
        ws.column_dimensions[get_column_letter(index)].width = width

    for offset, row in enumerate(rows, start=1):
        for index, value in enumerate(row, start=1):
            if isinstance(value, Decimal):
                value = float(value)
            elif isinstance(value, datetime):
                value = timezone.localtime(value).replace(tzinfo=None)
            cell = ws.cell(row=header_row + offset, column=index, value=value)
            if isinstance(value, float):
                cell.number_format = "#,##0.00"
            elif isinstance(value, datetime):
                cell.number_format = "dd mmm yyyy hh:mm"
            elif isinstance(value, date):
                cell.number_format = "dd mmm yyyy"

    ws.freeze_panes = ws.cell(row=header_row + 1, column=1)
    if rows:
        ws.auto_filter.ref = (
            f"A{header_row}:{get_column_letter(len(columns))}{header_row + len(rows)}"
        )
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0

    book.properties.creator = f"Mashava Ultra · {who}"
    book.properties.title = f"{title} — {event.name}"
    book.properties.identifier = reference

    buffer = io.BytesIO()
    book.save(buffer)
    return buffer.getvalue()
