"""Write the invented sample firm to sample/firm. Every person, company and fact is made up."""

from pathlib import Path

from docx import Document
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer

ROOT = Path(__file__).parent.parent / "sample" / "firm"

RENT = "Harbans Textiles v Lakeview Estates (eviction)"
CHEQUE = "Meher Traders v Bluepeak Agro (cheque bounce)"
SERVICE = "Asha Verdan v Northfield School (termination)"

FILES: dict[str, list[list[str]] | list[str] | str] = {
    f"{RENT}/lease deed.pdf": [
        [
            "LEASE DEED dated 1 April 2021 between Lakeview Estates Private Limited (the Lessor) and "
            "Harbans Textiles (the Lessee) for Shop No. 14, Canal Road, Ludhiana.",
            "1. Term. The lease is for five years from 1 April 2021 and ends on 31 March 2026.",
            "2. Rent. The Lessee shall pay a monthly rent of Rs. 85,000, on or before the seventh day "
            "of each month. The rent increases by 5 percent every year.",
            "3. Security deposit. The Lessee has paid an interest-free security deposit of Rs. 5,10,000.",
        ],
        [
            "4. Use. The premises shall be used only as a showroom and godown for textiles.",
            "5. Sub-letting. The Lessee shall not sub-let, assign or part with possession of any part of "
            "the premises without the prior written consent of the Lessor.",
            "6. Repairs. The Lessor shall carry out structural repairs, including repairs to the roof. "
            "The Lessee shall carry out day-to-day maintenance.",
        ],
        [
            "7. Termination. Either party may terminate this lease by giving three months' written notice.",
            "8. Default. If rent remains unpaid for two consecutive months, the Lessor may terminate the "
            "lease after giving thirty days' notice to cure the default.",
            "9. Disputes shall be subject to the jurisdiction of the courts at Ludhiana.",
        ],
    ],
    f"{RENT}/notice to quit.docx": [
        "Date: 12 August 2025",
        "To: Harbans Textiles, Shop No. 14, Canal Road, Ludhiana",
        "Our client Lakeview Estates states that you have sub-let the rear godown to one Pavit Garments "
        "since January 2025 without written consent, in breach of clause 5 of the lease deed.",
        "You are called upon to vacate the premises and hand over vacant possession within thirty days "
        "of receiving this notice.",
        "Our client further states that rent for June and July 2025 is unpaid.",
    ],
    f"{RENT}/client meeting note.docx": [
        "Meeting with Harbans Textiles, 20 August 2025.",
        "Client says Pavit Garments is a sister concern run by the client's son. No rent is charged to it.",
        "Client paid June rent by bank transfer on 5 June 2025 and July rent on 6 July 2025. "
        "Bank statement to be collected.",
        "Client says the lessor's manager, Mr. Dhanoa, visited in February 2025, saw the Pavit Garments "
        "signboard and raised no objection.",
        "The roof has leaked since the 2024 monsoon. Client spent Rs. 1,40,000 on repairs and wants it back.",
    ],
    f"{RENT}/bank statement extract.txt": (
        "Account of Harbans Textiles, extract\n"
        "05-06-2025  NEFT to Lakeview Estates  Rs. 1,03,318  June rent\n"
        "06-07-2025  NEFT to Lakeview Estates  Rs. 1,03,318  July rent\n"
        "11-07-2025  Payment to Sohal Roofing  Rs. 1,40,000  roof repair\n"
    ),
    f"{CHEQUE}/supply agreement.pdf": [
        [
            "SUPPLY AGREEMENT dated 10 January 2025 between Meher Traders (the Supplier) and Bluepeak Agro "
            "Private Limited (the Buyer) for the supply of fertiliser.",
            "1. Price. The Buyer shall pay Rs. 12,40,000 for 400 bags, within 45 days of delivery.",
            "2. Quality. The Buyer shall report any defect in writing within seven days of delivery. "
            "After that the goods are treated as accepted.",
        ],
        [
            "3. Interest. Late payment carries interest at 18 percent a year.",
            "4. Signatory. Cheques for the Buyer shall be signed by its director, Mr. Karan Oberai.",
        ],
    ],
    f"{CHEQUE}/bank return memo.txt": (
        "Bank return memo\nCheque No. 004518 for Rs. 12,40,000 dated 15 March 2025\n"
        "Drawer: Bluepeak Agro Private Limited\nPresented: 18 March 2025\n"
        "Returned unpaid: 20 March 2025\nReason: Funds insufficient\n"
    ),
    f"{CHEQUE}/demand notice.docx": [
        "Date: 2 April 2025. Sent by registered post to Bluepeak Agro Private Limited.",
        "Cheque No. 004518 for Rs. 12,40,000 was returned unpaid on 20 March 2025 for insufficient funds.",
        "You are called upon to pay Rs. 12,40,000 within fifteen days of receiving this notice, failing "
        "which our client will file a complaint under section 138 of the Negotiable Instruments Act, 1881.",
        "Tracking shows that the notice was delivered on 5 April 2025.",
    ],
    f"{CHEQUE}/reply to notice.docx": [
        "Date: 16 April 2025. Reply on behalf of Bluepeak Agro.",
        "The cheque was given only as security and not to discharge any debt.",
        "Sixty bags of fertiliser were found damp and unusable. Our client told the driver so by telephone.",
        "Our client is willing to pay Rs. 9,00,000 in full and final settlement.",
    ],
    f"{SERVICE}/appointment letter.pdf": [
        [
            "Northfield School, Ludhiana. Letter of appointment dated 3 July 2019 to Ms. Asha Verdan.",
            "You are appointed as a Mathematics teacher on a consolidated salary of Rs. 48,000 a month.",
            "You will be on probation for one year. After confirmation, your services may be ended by two "
            "months' notice or two months' salary in lieu of notice.",
        ],
        [
            "Leave. You are entitled to twelve days of casual leave and maternity leave as provided by law.",
            "Any misconduct will be dealt with only after a written charge sheet and an inquiry.",
        ],
    ],
    f"{SERVICE}/termination letter.docx": [
        "Date: 9 September 2025. To: Ms. Asha Verdan.",
        "The management has lost confidence in you. Your services are ended with immediate effect.",
        "You remained absent from 18 August 2025 to 5 September 2025 without leave.",
    ],
    f"{SERVICE}/emails with principal.txt": (
        "From: Asha Verdan\nTo: Principal\nDate: 14 August 2025\n"
        "I am expecting a baby and have been advised rest from 18 August. My medical certificate is "
        "attached. Please treat this as my application for maternity leave.\n\n"
        "From: Principal\nTo: Asha Verdan\nDate: 16 August 2025\n"
        "Received. I will forward it to the management. Please take care of your health.\n"
    ),
}


def pdf(path: Path, pages: list[list[str]]) -> None:
    style = getSampleStyleSheet()["BodyText"]
    story = []
    for number, page in enumerate(pages):
        if number:
            story.append(PageBreak())
        for text in page:
            story += [Paragraph(text, style), Spacer(1, 8)]
    SimpleDocTemplate(str(path), pagesize=A4, invariant=1).build(story)


def scanned(path: Path) -> None:
    """A page with only drawn shapes, which has no text to read, like a scan."""
    canvas = Canvas(str(path), pagesize=A4, invariant=1)
    for row in range(12):
        canvas.rect(72, 700 - row * 40, 380 - row * 11, 8, fill=1)
    canvas.save()


def main() -> None:
    for name, content in FILES.items():
        path = ROOT / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, str):
            path.write_text(content, encoding="utf-8", newline="\n")
        elif path.suffix == ".pdf":
            pdf(path, content)
        else:
            document = Document()
            for text in content:
                document.add_paragraph(text)
            document.save(str(path))
    scanned(ROOT / SERVICE / "medical certificate (scan).pdf")
    print(f"Wrote {len(FILES) + 1} files to {ROOT}")


if __name__ == "__main__":
    main()
