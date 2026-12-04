from io import BytesIO
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    Image,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)


HEADER = (
    "MAURITIUS CANE INDUSTRY AUTHORITY<br/>"
    "<i>Farmers Service Agency</i><br/>"
    "<b>Royal Road, St Pierre Near Traffic Center</b><br/>"
    "<b>Tel: 434 0262&nbsp;&nbsp; Fax: 434 1739&nbsp;&nbsp; E-mail: fsa.etu@mcia.mu</b>"
)


def _header(canvas, doc):
    canvas.saveState()
    canvas.setFont("Times-Bold", 11)
    canvas.drawCentredString(A4[0] / 2, A4[1] - 18 * mm, "MAURITIUS CANE INDUSTRY AUTHORITY")
    canvas.setFont("Times-BoldItalic", 10)
    canvas.drawCentredString(A4[0] / 2, A4[1] - 24 * mm, "Farmers Service Agency")
    canvas.setFont("Times-Bold", 10)
    canvas.drawCentredString(A4[0] / 2, A4[1] - 30 * mm, "Royal Road, St Pierre Near Traffic Center")
    canvas.drawCentredString(A4[0] / 2, A4[1] - 36 * mm, "Tel: 434 0262   Fax: 434 1739   E-mail: fsa.etu@mcia.mu")
    canvas.restoreState()


def build_quotation_pdf(
    supplier_name: str,
    procurement_ref: str,
    issue_date: str,
    closing_date: str,
    closing_time: str,
    items: list,
    validity: str = "1 month",
) -> bytes:
    output = BytesIO()
    doc = SimpleDocTemplate(
        output,
        pagesize=A4,
        rightMargin=14 * mm,
        leftMargin=14 * mm,
        topMargin=18 * mm,
        bottomMargin=14 * mm,
        title=f"Request for Quotation - {procurement_ref}",
    )
    styles = getSampleStyleSheet()
    body = ParagraphStyle(
        "QuotationBody",
        parent=styles["Normal"],
        fontName="Times-Roman",
        fontSize=9,
        leading=12,
    )
    small = ParagraphStyle(
        "QuotationSmall",
        parent=body,
        fontSize=8,
        leading=9,
    )
    center = ParagraphStyle(
        "QuotationCenter",
        parent=body,
        alignment=1,
    )
    content = []

    content.append(Spacer(1, 20 * mm))
    content.append(Paragraph("<b>QUOTATION (GOODS)</b>", center))
    content.append(Spacer(1, 4 * mm))
    content.append(Paragraph(
        f"<b>Procurement Ref. No. {procurement_ref}</b>",
        ParagraphStyle("Ref", parent=body, alignment=2),
    ))
    content.append(Spacer(1, 3 * mm))
    content.append(Paragraph(f"<b>To {supplier_name}</b>", body))
    content.append(Paragraph("".join("… " for _ in range(90)), body))

    invitation = (
        "The Mauritius Cane Industry Authority (FSA) hereby invites you to submit your quotation "
        "for the goods listed hereunder. Your offer should be made on this form, with any annex "
        "which you may wish to enclose, and should be sent by email on "
        "(bindia.rawoo@mcia.mu) marked Quotation Reference No "
        f"{procurement_ref}. Your quotation should reach the Public Body on or before "
        f"{closing_date} by {closing_time} hours latest."
    )
    content.append(Paragraph(invitation, body))
    content.append(Spacer(1, 4 * mm))
    content.append(Paragraph(f"<b>Date:</b> {issue_date}", body))
    content.append(Paragraph("<b>Signature:</b> B.R.Rawoo", body))
    content.append(Paragraph("<b>Title of Officer:</b> Assistant Procurement and Supply Officer", body))
    content.append(Spacer(1, 3 * mm))

    table_data = [[
        "Item\nNo",
        "Description",
        "Quantity*",
        "Unit of\nMeasure",
        "Rate\nRs",
        "Amount\nwithout\nVAT - Rs",
        "VAT\nRs",
        "Make\n&\nModel",
        "Country\nof Origin",
    ]]
    for index, item in enumerate(items, start=1):
        table_data.append([
            str(index),
            item["description"],
            str(item["quantity"]),
            "-",
            "",
            "",
            "",
            item.get("make", ""),
            item.get("country", ""),
        ])
    table = Table(table_data, colWidths=[8 * mm, 55 * mm, 13 * mm, 13 * mm, 14 * mm, 19 * mm, 13 * mm, 20 * mm, 16 * mm])
    table.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.8, colors.black),
        ("BACKGROUND", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Times-Bold"),
        ("FONTNAME", (0, 1), (-1, -1), "Times-Roman"),
        ("FONTSIZE", (0, 0), (-1, -1), 7.5),
        ("ALIGN", (0, 0), (-1, 0), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 2),
        ("RIGHTPADDING", (0, 0), (-1, -1), 2),
    ]))
    content.append(table)
    content.append(Spacer(1, 3 * mm))
    content.append(Paragraph(
        "<b>Remarks:</b> (*) Quantities may be increased or decreased by 10% at time of placement of order.",
        small,
    ))
    content.append(Paragraph("(a) Public Body’s requested delivery: 3 days from the date of placement of order.", small))
    content.append(Paragraph("(b) Bidder’s proposed delivery: within 3 days from date of placement of order.", small))
    content.append(Paragraph(
        f"(c) Validity of offer: {validity} as from closing date set for submission of quotations.",
        small,
    ))
    content.append(Spacer(1, 3 * mm))
    content.append(Paragraph("<b>Remarks [if any, from Bidder]:</b>", body))
    content.append(Paragraph("".join("… " for _ in range(90)), body))
    content.append(Paragraph(
        "We agree to supply the abovementioned good(s) at price(s) quoted by us and subject to conditions specified overleaf.",
        body,
    ))
    content.append(Spacer(1, 5 * mm))
    content.append(Paragraph("Date: …………………………………", body))
    content.append(Paragraph("<b>Bidder’s signature and seal</b>", body))

    content.append(PageBreak())
    content.append(Spacer(1, 15 * mm))
    content.append(Paragraph("<b>General Terms and Conditions Applicable</b>", body))

    terms = [
        ("1. Purchaser",
         "The Public Body inviting the Quotation is the Purchaser for the purpose of entering into contract with the successful bidder."),
        ("2. Supplier",
         "The Bidder having submitted the lowest price and whose offer is substantially responsive to the requirements specified shall be selected for award of contract and referred to as the Supplier."),
        ("3. Rights of the Public Body",
         "The Purchaser shall have the right to (a) ask for clarifications at time of evaluating quotations, (b) split the contract on an item basis or (c) reject all quotations. A Purchaser shall not be bound to accept the lowest or any quotation."),
        ("4. Prices",
         "Prices quoted shall be firm and fixed during validity period of quotation and for execution of contract."),
        ("5. Warranty",
         ""),
    ]
    for title, text in terms:
        content.append(Paragraph(f"<b>{title}</b>", body))
        if text:
            content.append(Paragraph(text, body))
        content.append(Spacer(1, 2 * mm))
    warranty = [
        "5.1 The Supplier warrants that the goods shall conform to the standards, specifications and related services as defined by the Purchaser in its Invitation for Quotation subject to any alternative proposal made by the Supplier in its response to the Purchaser’s Invitation for Quotation.",
        "5.2 The Supplier undertakes to make good, at its own cost and promptly, any deficiency in the supply of goods items and related services.",
        "5.3 The Supplier warrants that the goods items to be supplied are new and unused and that it shall attend promptly to any defect in the good items as per the warranty conditions mentioned in its offer.",
    ]
    for text in warranty:
        content.append(Paragraph(text, body))
        content.append(Spacer(1, 2 * mm))

    content.append(PageBreak())
    content.append(Spacer(1, 15 * mm))
    content.append(Paragraph("<b>6. Payment</b>", body))
    content.append(Paragraph(
        "The Purchaser undertakes to effect payment within 21 working days from receipt of invoice after supply "
        "of the goods items to the satisfaction of the Purchaser and subject to the Supplier submitting all required "
        "documents. Final payment shall be adjusted to reflect any non-compliance in the execution of the contract. "
        "In case the Supplier is an SME, payment will be effected within 14 working days.",
        body,
    ))

    doc.build(content, onFirstPage=_header, onLaterPages=_header)
    return output.getvalue()
