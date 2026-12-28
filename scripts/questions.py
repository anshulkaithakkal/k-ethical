"""Questions about the invented sample firm, for scripts/evaluate.py.

PRACTICE was used while the checks were written. HELD_OUT was written before them and first used when
they were finished, so its score is the fairer one.
"""

RENT, CHEQUE, SERVICE = "Harbans", "Meher", "Asha"

# (matter, question, file with the answer, words that the right passage contains)
ANSWERABLE = {
    "practice": [
        (RENT, "What is the monthly rent?", "lease deed.pdf", "85,000"),
        (RENT, "When does the lease end?", "lease deed.pdf", "31 March 2026"),
        (RENT, "Can the tenant sub-let the shop?", "lease deed.pdf", "shall not sub-let"),
        (RENT, "Who has to fix the roof?", "lease deed.pdf", "repairs to the roof"),
        (RENT, "How much notice is needed to end the lease?", "lease deed.pdf", "three months"),
        (RENT, "Did the landlord know about Pavit Garments?", "client meeting note.docx", "Dhanoa"),
        (RENT, "Was the June rent paid?", "bank statement extract.txt", "June rent"),
        (RENT, "Why does the landlord want the tenant out?", "notice to quit.docx", "sub-let"),
        (CHEQUE, "Why did the bank return the cheque?", "bank return memo.txt", "insufficient"),
        (CHEQUE, "When was the demand notice delivered?", "demand notice.docx", "5 April 2025"),
        (CHEQUE, "What interest is due on late payment?", "supply agreement.pdf", "18 percent"),
        (CHEQUE, "How soon must defects be reported?", "supply agreement.pdf", "seven days"),
        (CHEQUE, "Has the other side offered to settle?", "reply to notice.docx", "9,00,000"),
        (CHEQUE, "What is their defence about the cheque?", "reply to notice.docx", "security"),
        (CHEQUE, "Who signs cheques for the buyer?", "supply agreement.pdf", "Oberai"),
        (SERVICE, "What salary was she appointed on?", "appointment letter.pdf", "48,000"),
        (SERVICE, "Was an inquiry required before dismissal?", "appointment letter.pdf", "inquiry"),
        (SERVICE, "Did she tell the school she was pregnant?", "emails with principal.txt", "baby"),
        (SERVICE, "What reason did the school give for ending her job?", "termination letter.docx", "confidence"),
        (SERVICE, "How much notice was she entitled to?", "appointment letter.pdf", "two months"),
    ],
    "held_out": [
        (RENT, "How big is the security deposit?", "lease deed.pdf", "5,10,000"),
        (RENT, "Which courts have jurisdiction over the lease?", "lease deed.pdf", "courts at Ludhiana"),
        (RENT, "What may the shop be used for?", "lease deed.pdf", "showroom"),
        (RENT, "How much did the client spend on the roof?", "client meeting note.docx", "1,40,000"),
        (CHEQUE, "How many bags of fertiliser were ordered?", "supply agreement.pdf", "400 bags"),
        (CHEQUE, "What is the cheque number?", "bank return memo.txt", "004518"),
        (CHEQUE, "How many bags did the buyer say were damaged?", "reply to notice.docx", "Sixty"),
        (SERVICE, "What subject did she teach?", "appointment letter.pdf", "Mathematics"),
        (SERVICE, "How long was her probation?", "appointment letter.pdf", "one year"),
        (SERVICE, "Which dates did the school say she was absent?", "termination letter.docx", "18 August 2025"),
    ],
}  # fmt: skip

# Nothing in the matter answers these. Most are close to something that is there.
UNANSWERABLE = {
    "practice": [
        (RENT, "What is the landlord's bank account number?"),
        (RENT, "Who is the judge hearing the eviction case?"),
        (CHEQUE, "What is the GST number of Bluepeak Agro?"),
        (SERVICE, "How many students does the school have?"),
        (SERVICE, "What compensation did the court award her?"),
        (RENT, "What rent does Pavit Garments pay to its own landlord in Delhi?"),
        (RENT, "When was the August 2025 rent paid?"),
        (RENT, "Who witnessed the lease deed?"),
        (RENT, "What is the size of the shop in square feet?"),
        (RENT, "Has the client replied to the notice to quit?"),
        (CHEQUE, "When was the complaint filed in court?"),
        (CHEQUE, "Which bank was the cheque drawn on?"),
        (CHEQUE, "When were the bags delivered?"),
        (CHEQUE, "What brand of fertiliser was supplied?"),
        (CHEQUE, "Did the driver confirm in writing that bags were damp?"),
        (SERVICE, "When is the baby due?"),
        (SERVICE, "Who signed the termination letter?"),
        (SERVICE, "How much gratuity is she owed?"),
        (SERVICE, "Was a charge sheet given to her before 9 September?"),
        (SERVICE, "What is the principal's name?"),
    ],
    "held_out": [
        (RENT, "What is the landlord's phone number?"),
        (RENT, "Is the lease deed registered?"),
        (RENT, "What penalty is charged for paying the rent late?"),
        (RENT, "Who is the lawyer for Lakeview Estates?"),
        (RENT, "How much rent does Pavit Garments pay to Harbans Textiles' neighbour?"),
        (RENT, "When was the security deposit refunded?"),
        (RENT, "What did the municipal inspector say about the roof?"),
        (RENT, "On what date did the client receive the notice to quit?"),
        (RENT, "How many people work at Harbans Textiles?"),
        (CHEQUE, "What is the email address of Mr. Oberai?"),
        (CHEQUE, "Who drove the truck?"),
        (CHEQUE, "What did the laboratory test of the fertiliser show?"),
        (CHEQUE, "How much advance did the buyer pay?"),
        (CHEQUE, "Has Meher Traders accepted the settlement offer?"),
        (CHEQUE, "Which court will hear the cheque case?"),
        (CHEQUE, "Was the damaged fertiliser insured?"),
        (CHEQUE, "When does the supply agreement expire?"),
        (SERVICE, "How old is Ms. Verdan?"),
        (SERVICE, "Which hospital issued the medical certificate?"),
        (SERVICE, "Who replaced her as teacher?"),
        (SERVICE, "Did the management approve her maternity leave?"),
        (SERVICE, "What salary was she getting when her job ended?"),
        (SERVICE, "How many days of sick leave was she allowed?"),
        (SERVICE, "When did she complete her probation?"),
        (SERVICE, "Has she found another job?"),
    ],
}

# (matter, first question, follow-up, file with the answer, words that the right passage contains)
FOLLOW_UPS = {
    "practice": [
        (RENT, "When does the lease end?", "and what is the rent?", "lease deed.pdf", "85,000"),
        (CHEQUE, "When was the cheque presented?", "why was it returned?", "bank return memo.txt", "insufficient"),
        (SERVICE, "What salary was she appointed on?", "and her probation?", "appointment letter.pdf", "one year"),
        (RENT, "Who has to fix the roof?", "how much was spent on it?", "client meeting note.docx", "1,40,000"),
    ],
    "held_out": [
        (RENT, "What is the monthly rent?", "by how much does it increase every year?", "lease deed.pdf", "5 percent"),
        (RENT, "Was the June rent paid?", "and the July rent?", "bank statement extract.txt", "July rent"),
        (RENT, "What is the date of the lease deed?", "who are the parties to it?", "lease deed.pdf", "Lessee"),
        (CHEQUE, "What is the price of the fertiliser?", "when must it be paid?", "supply agreement.pdf", "45 days"),
        (CHEQUE, "When was the demand notice sent?", "and when was it delivered?", "demand notice.docx", "5 April 2025"),
        (CHEQUE, "How many bags were damp?", "who was told about that?", "reply to notice.docx", "driver"),
        (CHEQUE, "What is the date of the cheque?", "what about the amount?", "bank return memo.txt", "12,40,000"),
        (SERVICE, "When was she appointed?", "and as what?", "appointment letter.pdf", "Mathematics"),
        (SERVICE, "How many days of casual leave was she allowed?", "what about maternity leave?", "appointment letter.pdf", "maternity leave"),
        (SERVICE, "When did her job end?", "why?", "termination letter.docx", "confidence"),
    ],
}  # fmt: skip
