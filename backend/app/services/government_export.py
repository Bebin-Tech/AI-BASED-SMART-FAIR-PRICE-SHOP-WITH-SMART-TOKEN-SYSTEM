import csv
from io import BytesIO, StringIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import LongTable, Paragraph, SimpleDocTemplate, Spacer, TableStyle

from app.schemas.government import GovernmentOverview, ReportRow

HEADERS = (
    "Area / shop", "Shop code", "District", "Shops", "Active", "Bookings", "Completed",
    "Pending", "Cancelled", "Receipts", "Open cases", "Low stock",
)
FIELDS = tuple(ReportRow.model_fields)
NAVY = colors.HexColor("#102e4a")


def table_rows(report: GovernmentOverview) -> list[tuple]:
    return [HEADERS, *(tuple(getattr(row, field) for field in FIELDS) for row in [report.snapshot, *report.items])]


def spreadsheet_safe(value):
    if isinstance(value, str) and (value.lstrip().startswith(("=", "+", "-", "@")) or value.startswith(("\t", "\r", "\n"))):
        return "'" + value
    return value


def csv_report(report: GovernmentOverview) -> bytes:
    stream = StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(("Start date", "End date", "Stock and open cases as of"))
    writer.writerow((report.start, report.end, report.today))
    writer.writerow(())
    writer.writerows(tuple(spreadsheet_safe(value) for value in row) for row in table_rows(report))
    return stream.getvalue().encode("utf-8-sig")


def pdf_report(report: GovernmentOverview) -> bytes:
    stream = BytesIO()
    styles = getSampleStyleSheet()
    styles["Normal"].fontSize = 8
    styles["Normal"].leading = 10
    table_data = [[Paragraph(escape(str(value or "")), styles["Normal"]) if isinstance(value, str)
                   else str(value) if value is not None else "" for value in row]
                  for row in table_rows(report)[1:]]
    table = LongTable([HEADERS, *table_data], colWidths=[132, 70, 96, 40, 42, 55, 60, 48, 55, 46, 60, 52],
                      repeatRows=1, hAlign="LEFT")
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.HexColor("#eaf1f6"), colors.white]),
    ]))
    doc = SimpleDocTemplate(stream, pagesize=landscape(A4), leftMargin=18, rightMargin=18,
                            title="Public Distribution System | Operations report")
    doc.build([
        Paragraph("Public Distribution System", styles["Heading2"]),
        Paragraph("Government operations report", styles["Title"]),
        Paragraph(f"Service dates {report.start} to {report.end}. Stock and open cases as of {report.today}.",
                  styles["Normal"]),
        Spacer(1, 12),
        table,
    ])
    return stream.getvalue()
