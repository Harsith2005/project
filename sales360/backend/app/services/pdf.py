"""PDF rendering for proposals and invoices (ReportLab)."""
import io

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

INDIGO = colors.HexColor("#4F46E5")
SLATE = colors.HexColor("#0F172A")
MUTED = colors.HexColor("#64748B")
BORDER = colors.HexColor("#E2E8F0")

_styles = getSampleStyleSheet()
H1 = ParagraphStyle("h1", parent=_styles["Heading1"], fontName="Helvetica-Bold", fontSize=20, textColor=SLATE,
                    spaceAfter=2)
SMALL = ParagraphStyle("small", parent=_styles["Normal"], fontSize=8.5, textColor=MUTED, leading=11)
BODY = ParagraphStyle("body", parent=_styles["Normal"], fontSize=9.5, textColor=SLATE, leading=13)
LABEL = ParagraphStyle("label", parent=SMALL, fontName="Helvetica-Bold", textColor=MUTED)


def _esc(text) -> str:
    return (str(text or "")).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("\n", "<br/>")


def _header(org, title: str, number: str, meta: list[tuple[str, str]]):
    left = [Paragraph(f'<font color="#4F46E5"><b>{_esc(org.name)}</b></font>', BODY),
            Paragraph(_esc(org.address or ""), SMALL), Paragraph(_esc(org.email or ""), SMALL)]
    right = [Paragraph(title, H1), Paragraph(_esc(number), BODY)] + \
        [Paragraph(f"<b>{_esc(k)}:</b> {_esc(v)}", SMALL) for k, v in meta]
    t = Table([[left, right]], colWidths=[95 * mm, 80 * mm])
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("ALIGN", (1, 0), (1, 0), "RIGHT")]))
    return t


def _table(rows, widths, money_cols=()):
    t = Table(rows, colWidths=widths, repeatRows=1)
    style = [
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"), ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("TEXTCOLOR", (0, 0), (-1, 0), MUTED), ("LINEBELOW", (0, 0), (-1, 0), 0.8, BORDER),
        ("LINEBELOW", (0, 1), (-1, -1), 0.4, BORDER), ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]
    for c in money_cols:
        style.append(("ALIGN", (c, 0), (c, -1), "RIGHT"))
    t.setStyle(TableStyle(style))
    return t


def _totals(rows):
    t = Table(rows, colWidths=[45 * mm, 35 * mm], hAlign="RIGHT")
    t.setStyle(TableStyle([("ALIGN", (1, 0), (1, -1), "RIGHT"), ("FONTSIZE", (0, 0), (-1, -1), 9),
                           ("TEXTCOLOR", (0, 0), (0, -1), MUTED), ("LINEABOVE", (0, -1), (-1, -1), 0.8, SLATE),
                           ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold")]))
    return t


def _build(story) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm,
                            bottomMargin=16 * mm, title="HARG03 document")
    doc.build(story)
    return buf.getvalue()


def render_proposal_pdf(org, proposal, v) -> bytes:
    cur = v.currency
    story = [
        _header(org, "PROPOSAL", f"{proposal.code} · Version {v.version_number}",
                [("Status", proposal.status.replace("_", " ").title()), ("Valid until", v.valid_until.isoformat()),
                 ("Date", v.created_at.date().isoformat())]),
        Spacer(1, 8 * mm),
        Paragraph("PREPARED FOR", LABEL),
        Paragraph(f"<b>{_esc(proposal.client_name)}</b>", BODY),
        Paragraph(_esc(proposal.client_address or ""), SMALL),
        Paragraph(_esc(proposal.client_email or ""), SMALL),
        Spacer(1, 6 * mm),
        Paragraph(f"<b>{_esc(proposal.title)}</b>", BODY), Spacer(1, 3 * mm),
        _table([["Service", "Qty", "Unit price", "Discount", "Tax %", "Amount"],
                [Paragraph(_esc(v.service_description), BODY), f"{v.quantity}", f"{cur} {v.unit_price:,.2f}",
                 f"{v.discount:,.2f}", f"{v.tax_rate}", f"{cur} {v.gross_amount - v.discount:,.2f}"]],
               [70 * mm, 14 * mm, 26 * mm, 20 * mm, 14 * mm, 30 * mm], money_cols=(2, 3, 5)),
        Spacer(1, 4 * mm),
        _totals([["Gross", f"{cur} {v.gross_amount:,.2f}"], ["Discount", f"- {v.discount:,.2f}"],
                 ["Tax", f"{v.tax_amount:,.2f}"], ["Total", f"{cur} {v.total_amount:,.2f}"]]),
        Spacer(1, 8 * mm),
    ]
    if v.payment_terms:
        story += [Paragraph("PAYMENT TERMS", LABEL), Paragraph(_esc(v.payment_terms), BODY), Spacer(1, 4 * mm)]
    if v.delivery_timeline:
        story += [Paragraph("DELIVERY TIMELINE", LABEL), Paragraph(_esc(v.delivery_timeline), BODY)]
    return _build(story)


def render_invoice_pdf(org, inv) -> bytes:
    cur = inv.currency
    status = inv.status.replace("_", " ").upper()
    rows = [["Description", "Qty", "Unit price", "Discount", "Tax %", "Tax", "Total"]]
    for it in inv.items:
        rows.append([Paragraph(_esc(it.description), BODY), f"{it.quantity}", f"{it.unit_price:,.2f}",
                     f"{it.discount:,.2f}", f"{it.tax_rate}", f"{it.tax_amount:,.2f}", f"{it.line_total:,.2f}"])
    story = [
        _header(org, "INVOICE", inv.invoice_number or f"DRAFT {inv.code}",
                [("Status", status), ("Invoice date", inv.invoice_date.isoformat()),
                 ("Due date", inv.due_date.isoformat())]),
        Spacer(1, 8 * mm),
        Paragraph("BILL TO", LABEL), Paragraph(f"<b>{_esc(inv.billing_name)}</b>", BODY),
        Paragraph(_esc(inv.billing_address or ""), SMALL), Spacer(1, 6 * mm),
        _table(rows, [62 * mm, 14 * mm, 24 * mm, 20 * mm, 13 * mm, 20 * mm, 24 * mm], money_cols=(2, 3, 5, 6)),
        Spacer(1, 4 * mm),
        _totals([["Subtotal", f"{inv.subtotal:,.2f}"], ["Discount", f"- {inv.discount_total:,.2f}"],
                 ["Tax", f"{inv.tax_total:,.2f}"], ["Total", f"{cur} {inv.total:,.2f}"]]),
        Spacer(1, 3 * mm),
        _totals([["Paid", f"{inv.amount_paid:,.2f}"], ["Credited", f"{inv.amount_credited:,.2f}"],
                 ["Balance due", f"{cur} {inv.outstanding:,.2f}"]]),
    ]
    if inv.notes:
        story += [Spacer(1, 6 * mm), Paragraph("NOTES", LABEL), Paragraph(_esc(inv.notes), BODY)]
    if inv.status == "draft":
        story += [Spacer(1, 6 * mm), Paragraph("<b>DRAFT – not a valid tax invoice until issued.</b>", SMALL)]
    return _build(story)
