"""Synthetic contract page texts (Phase L3).

Every page is invented content for testing only. No real company, no
real person, no real contract, no legal advice. Each file generated
from these texts carries the same notice in its first line. The texts
are the single source of truth: ``corpus.py`` materialises them into
fixture files and builds the manifest from them, so the files and the
code can never drift apart.

Page keys are ``<contract>-v<version>-p<page>``. Version 2 pages are
deliberate small revisions of version 1 (a changed term, a changed
cap), the way a real redline would look.
"""

SYNTHETIC_NOTICE = "SYNTHETIC FIXTURE — invented content for testing only; not a real contract."

PAGES: dict[str, str] = {
    # --- Mutual Non-Disclosure Agreement, version 1 -----------------------
    "nda-v1-p1": """SYNTHETIC FIXTURE — invented content for testing only; not a real contract.

MUTUAL NON-DISCLOSURE AGREEMENT — PAGE 1 OF 3

1. DEFINITIONS
1.1 "Confidential Information" means all information disclosed by one
party ("Discloser") to the other ("Recipient") in connection with the
proposed supply of precision components, whether in writing, orally,
or by inspection, and marked or identified as confidential at the time
of disclosure.
1.2 "Representatives" means the Recipient's directors, employees, and
professional advisers who need to know the Confidential Information
for the Purpose.
1.3 "Purpose" means evaluating a possible commercial relationship
between the parties.

2. CONFIDENTIALITY OBLIGATIONS
2.1 The Recipient shall keep the Confidential Information strictly
confidential and shall not disclose it to any person other than its
Representatives.
2.2 The Recipient shall use the Confidential Information only for the
Purpose and shall protect it with at least the same care as it uses
for its own confidential information, and in any event with reasonable
care.
2.3 The Recipient shall ensure each Representative is bound by
confidentiality obligations no less strict than those in this
Agreement and is made aware that the information is confidential.
""",
    "nda-v1-p2": """SYNTHETIC FIXTURE — invented content for testing only; not a real contract.

MUTUAL NON-DISCLOSURE AGREEMENT — PAGE 2 OF 3

3. EXCLUSIONS
3.1 The obligations in clause 2 do not apply to information that:
(a) is or becomes public through no fault of the Recipient;
(b) was already known to the Recipient before disclosure, as shown by
its written records; (c) is received from a third party who is not
under a confidentiality obligation; or (d) is independently developed
by the Recipient without use of the Confidential Information.
3.2 If the Recipient is required by law or a court to disclose
Confidential Information, it shall give the Discloser prompt notice
where lawful and shall disclose only the minimum required.

4. RETURN AND DESTRUCTION
4.1 On the Discloser's written request, the Recipient shall promptly
return or destroy all copies of the Confidential Information, except
one copy retained solely for legal compliance, which remains subject
to this Agreement.
4.2 The Recipient shall confirm destruction in writing within 10
business days of the request.

5. NO LICENCE
5.1 Nothing in this Agreement grants any licence or right in any
intellectual property. All Confidential Information remains the
property of the Discloser.
""",
    "nda-v1-p3": """SYNTHETIC FIXTURE — invented content for testing only; not a real contract.

MUTUAL NON-DISCLOSURE AGREEMENT — PAGE 3 OF 3

6. TERM
6.1 This Agreement starts on the Effective Date and continues for 24
months. The obligations in clause 2 survive for 3 years after the
Agreement ends.

7. REMEDIES
7.1 The parties agree that a breach may cause irreparable harm for
which money alone would be an inadequate remedy, and the Discloser
may seek injunctive relief in addition to any other remedy.

8. GOVERNING LAW
8.1 This Agreement is governed by the laws of England and Wales. The
parties submit to the exclusive jurisdiction of the courts of England
and Wales.

9. GENERAL
9.1 This Agreement is the entire agreement on its subject matter. It
may be signed in counterparts. No variation is effective unless in
writing and signed by both parties.

Signed for Meridian Fabricators Ltd: ____________________ Date: ______
Signed for Northwind Trading Co: ________________________ Date: ______
""",
    # --- Mutual Non-Disclosure Agreement, version 2 (revised) -------------
    "nda-v2-p1": """SYNTHETIC FIXTURE — invented content for testing only; not a real contract.

MUTUAL NON-DISCLOSURE AGREEMENT — PAGE 1 OF 3 (VERSION 2)

1. DEFINITIONS
1.1 "Confidential Information" means all information disclosed by one
party ("Discloser") to the other ("Recipient") in connection with the
proposed supply of precision components, whether in writing, orally,
or by inspection, and marked or identified as confidential at the time
of disclosure.
1.2 "Representatives" means the Recipient's directors, employees, and
professional advisers who need to know the Confidential Information
for the Purpose.
1.3 "Purpose" means evaluating a possible commercial relationship
between the parties, including any pilot production run.

2. CONFIDENTIALITY OBLIGATIONS
2.1 The Recipient shall keep the Confidential Information strictly
confidential and shall not disclose it to any person other than its
Representatives.
2.2 The Recipient shall use the Confidential Information only for the
Purpose and shall protect it with at least the same care as it uses
for its own confidential information, and in any event with reasonable
care.
2.3 The Recipient shall ensure each Representative is bound by
confidentiality obligations no less strict than those in this
Agreement and is made aware that the information is confidential.
""",
    "nda-v2-p2": """SYNTHETIC FIXTURE — invented content for testing only; not a real contract.

MUTUAL NON-DISCLOSURE AGREEMENT — PAGE 2 OF 3 (VERSION 2)

3. EXCLUSIONS
3.1 The obligations in clause 2 do not apply to information that:
(a) is or becomes public through no fault of the Recipient;
(b) was already known to the Recipient before disclosure, as shown by
its written records; (c) is received from a third party who is not
under a confidentiality obligation; or (d) is independently developed
by the Recipient without use of the Confidential Information.
3.2 If the Recipient is required by law or a court to disclose
Confidential Information, it shall give the Discloser prompt notice
where lawful and shall disclose only the minimum required.

4. RETURN AND DESTRUCTION
4.1 On the Discloser's written request, the Recipient shall promptly
return or destroy all copies of the Confidential Information, except
one copy retained solely for legal compliance, which remains subject
to this Agreement.
4.2 The Recipient shall confirm destruction in writing within 10
business days of the request.

5. NO LICENCE
5.1 Nothing in this Agreement grants any licence or right in any
intellectual property. All Confidential Information remains the
property of the Discloser.
""",
    "nda-v2-p3": """SYNTHETIC FIXTURE — invented content for testing only; not a real contract.

MUTUAL NON-DISCLOSURE AGREEMENT — PAGE 3 OF 3 (VERSION 2)

6. TERM
6.1 This Agreement starts on the Effective Date and continues for 36
months. The obligations in clause 2 survive for 5 years after the
Agreement ends.

7. REMEDIES
7.1 The parties agree that a breach may cause irreparable harm for
which money alone would be an inadequate remedy, and the Discloser
may seek injunctive relief in addition to any other remedy.

8. GOVERNING LAW
8.1 This Agreement is governed by the laws of England and Wales. The
parties submit to the exclusive jurisdiction of the courts of England
and Wales.

9. GENERAL
9.1 This Agreement is the entire agreement on its subject matter. It
may be signed in counterparts. No variation is effective unless in
writing and signed by both parties.

Signed for Meridian Fabricators Ltd: ____________________ Date: ______
Signed for Northwind Trading Co: ________________________ Date: ______
""",
    # --- Master Services Agreement, version 1 -----------------------------
    "msa-v1-p1": """SYNTHETIC FIXTURE — invented content for testing only; not a real contract.

MASTER SERVICES AGREEMENT — PAGE 1 OF 5

1. SERVICES
1.1 The Supplier shall provide the freight forwarding and customs
clearance services described in Schedule 1 (the "Services") with
reasonable skill and care, in accordance with good industry practice.
1.2 The Supplier shall provide a named account manager and shall give
the Customer 30 days' notice of any change to that person.
1.3 Any change to the Services must be agreed in writing and recorded
in a change note signed by both parties.

2. FEES AND PAYMENT
2.1 The Customer shall pay the fees in Schedule 2. Fees are exclusive
of value added tax, which is payable in addition at the applicable
rate.
2.2 Invoices are payable within 30 days of receipt. Amounts overdue
by more than 14 days bear interest at 4% per year above the Bank of
England base rate, accruing daily.
2.3 The Supplier may increase the fees once per year by no more than
the increase in the Consumer Prices Index over the preceding 12
months, on 60 days' written notice.
""",
    "msa-v1-p2": """SYNTHETIC FIXTURE — invented content for testing only; not a real contract.

MASTER SERVICES AGREEMENT — PAGE 2 OF 5

3. SERVICE LEVELS
3.1 The Supplier shall meet the service levels in Schedule 3. If a
service level is missed in a calendar month, the Customer receives a
service credit of 5% of that month's fees for each missed level, up
to a maximum of 15% of that month's fees.
3.2 Service credits are the Customer's only remedy for a missed
service level, unless the same level is missed in three consecutive
months, in which case the Customer may terminate under clause 8.
3.3 The Supplier shall report performance against Schedule 3 monthly,
within 10 business days of the month end.

4. SUPPORT
4.1 The Supplier shall provide a support desk during business hours
(09:00 to 17:00, Monday to Friday, excluding public holidays in
England) and an out-of-hours contact for urgent shipment problems.
4.2 The Supplier shall acknowledge a support request within 4 business
hours and shall keep the Customer informed of progress until the
request is resolved.
""",
    "msa-v1-p3": """SYNTHETIC FIXTURE — invented content for testing only; not a real contract.

MASTER SERVICES AGREEMENT — PAGE 3 OF 5

5. WARRANTIES
5.1 Each party warrants that it has the authority to enter into this
Agreement and that it will comply with all applicable laws.
5.2 The Supplier warrants that the Services will be performed by
suitably qualified staff and will conform in all material respects to
Schedule 1.
5.3 Except as expressly stated, all other warranties are excluded to
the fullest extent permitted by law.

6. LIABILITY
6.1 Neither party limits its liability for death or personal injury
caused by negligence, fraud, or any liability that cannot be limited
by law.
6.2 Subject to clause 6.1, each party's total aggregate liability in
any 12-month period is limited to £250,000.
6.3 Neither party is liable for loss of profits, loss of revenue,
loss of business, or indirect or consequential loss, even if advised
of the possibility of such loss.
""",
    "msa-v1-p4": """SYNTHETIC FIXTURE — invented content for testing only; not a real contract.

MASTER SERVICES AGREEMENT — PAGE 4 OF 5

7. INDEMNITY AND INTELLECTUAL PROPERTY
7.1 The Supplier shall indemnify the Customer against any claim that
the Services infringe a third party's intellectual property rights,
provided the Customer gives prompt notice and sole control of the
defence to the Supplier.
7.2 All intellectual property in materials created by the Supplier
specifically for the Customer belongs to the Customer on payment of
the relevant fees. The Supplier retains ownership of its pre-existing
materials and grants the Customer a licence to use them for the
Services.
7.3 Neither party shall use the other's trade marks without written
consent.

8. TERM AND TERMINATION
8.1 This Agreement starts on the Effective Date and continues for an
initial term of 24 months, then renews automatically for successive
12-month periods unless either party gives 90 days' written notice.
8.2 Either party may terminate immediately if the other commits a
material breach that is not remedied within 30 days of written
notice, or becomes insolvent.
""",
    "msa-v1-p5": """SYNTHETIC FIXTURE — invented content for testing only; not a real contract.

MASTER SERVICES AGREEMENT — PAGE 5 OF 5

9. GOVERNING LAW AND DISPUTES
9.1 This Agreement is governed by the laws of England and Wales.
9.2 The parties shall first attempt to resolve any dispute by
negotiation between senior managers for 30 days. If unresolved, the
dispute shall be finally settled by arbitration in London under the
rules of the London Court of International Arbitration.

10. GENERAL
10.1 This Agreement, with its Schedules, is the entire agreement
between the parties on its subject matter.
10.2 No party may assign this Agreement without the other's written
consent, except to a group company on notice.
10.3 If any provision is unenforceable, the remaining provisions
continue in effect. No failure to enforce a right is a waiver of it.

Signed for Northwind Trading Co: ________________________ Date: ______
Signed for Meridian Fabricators Ltd: _____________________ Date: ______
""",
    # --- Supply Agreement, version 1 --------------------------------------
    "supply-v1-p1": """SYNTHETIC FIXTURE — invented content for testing only; not a real contract.

SUPPLY AGREEMENT — PAGE 1 OF 4

1. PRODUCTS AND ORDERS
1.1 The Supplier shall supply the packaging materials listed in
Schedule 1 (the "Products") in accordance with this Agreement.
1.2 The Customer shall order Products by written purchase order
stating the product, quantity, delivery address, and required
delivery date. The Supplier shall confirm each order within 3
business days.
1.3 The Customer shall order a minimum of 10,000 units per quarter.
If the minimum is not met, the Supplier may charge a shortfall fee
of £500 per quarter.

2. PRICES
2.1 Prices are as set out in Schedule 1 and are fixed for the first
12 months. After that, the Supplier may adjust prices once per year
on 60 days' notice, by no more than 5%.
2.2 Prices exclude value added tax and delivery charges, which are
payable in addition.
""",
    "supply-v1-p2": """SYNTHETIC FIXTURE — invented content for testing only; not a real contract.

SUPPLY AGREEMENT — PAGE 2 OF 4

3. DELIVERY
3.1 The Supplier shall deliver the Products to the address in the
purchase order on or before the required delivery date. Time of
delivery is of the essence for the first delivery of each quarter.
3.2 Risk in the Products passes to the Customer on delivery.
Ownership passes on full payment.
3.3 If the Supplier cannot meet a delivery date, it shall notify the
Customer within 2 business days and propose a revised date. If the
delay exceeds 14 days, the Customer may cancel that order without
liability.

4. INSPECTION AND ACCEPTANCE
4.1 The Customer shall inspect the Products within 5 business days
of delivery and notify the Supplier of any defect or shortage.
4.2 Products not rejected within that period are deemed accepted,
except for latent defects discovered within 6 months of delivery.
""",
    "supply-v1-p3": """SYNTHETIC FIXTURE — invented content for testing only; not a real contract.

SUPPLY AGREEMENT — PAGE 3 OF 4

5. WARRANTIES
5.1 The Supplier warrants that the Products conform to Schedule 1,
are of satisfactory quality, and are free from material defects in
materials and workmanship for 12 months from delivery.
5.2 The Customer's sole remedy for a breach of clause 5.1 is repair,
replacement, or a refund of the price of the affected Products, at
the Supplier's option.

6. LIABILITY
6.1 Neither party limits its liability for death or personal injury
caused by negligence, fraud, or any liability that cannot be limited
by law.
6.2 Subject to clause 6.1, each party's total aggregate liability
under this Agreement is limited to £100,000.
6.3 Neither party is liable for loss of profits or indirect or
consequential loss.
""",
    "supply-v1-p4": """SYNTHETIC FIXTURE — invented content for testing only; not a real contract.

SUPPLY AGREEMENT — PAGE 4 OF 4

7. TERM AND TERMINATION
7.1 This Agreement starts on the Effective Date and continues for 36
months, then renews for successive 12-month periods unless either
party gives 90 days' written notice.
7.2 Either party may terminate immediately for a material breach not
remedied within 30 days of written notice, or on the other's
insolvency.

8. GOVERNING LAW
8.1 This Agreement is governed by the laws of Singapore. The parties
submit to the non-exclusive jurisdiction of the courts of Singapore.

9. GENERAL
9.1 This Agreement is the entire agreement on its subject matter. It
may be signed in counterparts. No variation is effective unless in
writing and signed by both parties.

Signed for BluePeak Logistics Ltd: ______________________ Date: ______
Signed for Northwind Trading Co: ________________________ Date: ______
""",
    # --- Supply Agreement, version 2 (revised) ----------------------------
    "supply-v2-p1": """SYNTHETIC FIXTURE — invented content for testing only; not a real contract.

SUPPLY AGREEMENT — PAGE 1 OF 4 (VERSION 2)

1. PRODUCTS AND ORDERS
1.1 The Supplier shall supply the packaging materials listed in
Schedule 1 (the "Products") in accordance with this Agreement.
1.2 The Customer shall order Products by written purchase order
stating the product, quantity, delivery address, and required
delivery date. The Supplier shall confirm each order within 3
business days.
1.3 The Customer shall order a minimum of 12,000 units per quarter.
If the minimum is not met, the Supplier may charge a shortfall fee
of £750 per quarter.

2. PRICES
2.1 Prices are as set out in Schedule 1 and are fixed for the first
12 months. After that, the Supplier may adjust prices once per year
on 60 days' notice, by no more than 5%.
2.2 Prices exclude value added tax and delivery charges, which are
payable in addition.
""",
    "supply-v2-p2": """SYNTHETIC FIXTURE — invented content for testing only; not a real contract.

SUPPLY AGREEMENT — PAGE 2 OF 4 (VERSION 2)

3. DELIVERY
3.1 The Supplier shall deliver the Products to the address in the
purchase order on or before the required delivery date. Time of
delivery is of the essence for the first delivery of each quarter.
3.2 Risk in the Products passes to the Customer on delivery.
Ownership passes on full payment.
3.3 If the Supplier cannot meet a delivery date, it shall notify the
Customer within 2 business days and propose a revised date. If the
delay exceeds 14 days, the Customer may cancel that order without
liability.

4. INSPECTION AND ACCEPTANCE
4.1 The Customer shall inspect the Products within 5 business days
of delivery and notify the Supplier of any defect or shortage.
4.2 Products not rejected within that period are deemed accepted,
except for latent defects discovered within 6 months of delivery.
""",
    "supply-v2-p3": """SYNTHETIC FIXTURE — invented content for testing only; not a real contract.

SUPPLY AGREEMENT — PAGE 3 OF 4 (VERSION 2)

5. WARRANTIES
5.1 The Supplier warrants that the Products conform to Schedule 1,
are of satisfactory quality, and are free from material defects in
materials and workmanship for 12 months from delivery.
5.2 The Customer's sole remedy for a breach of clause 5.1 is repair,
replacement, or a refund of the price of the affected Products, at
the Supplier's option.

6. LIABILITY
6.1 Neither party limits its liability for death or personal injury
caused by negligence, fraud, or any liability that cannot be limited
by law.
6.2 Subject to clause 6.1, each party's total aggregate liability
under this Agreement is limited to £150,000.
6.3 Neither party is liable for loss of profits or indirect or
consequential loss.
""",
    "supply-v2-p4": """SYNTHETIC FIXTURE — invented content for testing only; not a real contract.

SUPPLY AGREEMENT — PAGE 4 OF 4 (VERSION 2)

7. TERM AND TERMINATION
7.1 This Agreement starts on the Effective Date and continues for 36
months, then renews for successive 12-month periods unless either
party gives 90 days' written notice.
7.2 Either party may terminate immediately for a material breach not
remedied within 30 days of written notice, or on the other's
insolvency.

8. GOVERNING LAW
8.1 This Agreement is governed by the laws of Singapore. The parties
submit to the non-exclusive jurisdiction of the courts of Singapore.

9. GENERAL
9.1 This Agreement is the entire agreement on its subject matter. It
may be signed in counterparts. No variation is effective unless in
writing and signed by both parties.

Signed for BluePeak Logistics Ltd: ______________________ Date: ______
Signed for Northwind Trading Co: ________________________ Date: ______
""",
}
