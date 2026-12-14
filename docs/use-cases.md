# Use cases (18) and FR traceability

> Source: Google Doc "Copy of Sàn TMDT cho việc ăn chay", tab "Use Case Modelling (EN)", exported 2026-12-14. Do not edit here; the Doc is the master.

## Diagrams

- ![ov1](img/ov1.png)
- ![ov2](img/ov2.png)
- ![uc1](img/uc1.png)
- ![uc2](img/uc2.png)
- ![uc3](img/uc3.png)
- ![uc4](img/uc4.png)
- ![uc5](img/uc5.png)

Full FR-001..FR-040 and NFR-001..NFR-018 wording is only on Canva slides 16–26 (as images). The traceability list at the end of this file gives each FR its name, use cases and DFD processes.

## Model overview

The model has 18 use cases, 7 actors (5 people and 2 external systems), 5 use case diagrams (one per actor group, with 6 included and 4 extending use cases drawn inside) and 10 activity diagrams. Each bar shows how many use cases an actor takes part in, split into primary, supporting and offstage roles.

The matrix traces each use case to its actors and to the activity diagram that details it. 11 of the 18 use cases have an activity diagram; UC04, UC08, UC10, UC11, UC12, UC14 and UC18 do not have one yet.

## Use Case Modeling

The scope is the vegetarian food marketplace software. Seven actors stand outside the software boundary, including the marketplace's own staff. Each numbered oval (UC01–UC18) is a user goal. The unnumbered ovals are «include» or «extend» use cases, drawn inside the same diagram next to the use case they belong to; extending use cases are shown in orange. Each actor appears once per diagram. A primary actor is linked to its own goal use cases, while a supporting actor is linked only to the included or extending use case where it provides its service, never to the primary actor's goal. Each specification below classifies its actors as primary (starts the use case to reach a goal), supporting (provides a service the use case needs) or offstage (does not take part but receives or is affected by the result). In every diagram, primary actors are on the left and supporting actors on the right, and the use cases are grouped so that each actor has only one role per diagram. Offstage actors are named only in the specifications, because they do not interact with the system in that use case.

Seller side. The seller is the primary actor: they register, submit products for review, update price and batch, and process the delivery of their orders. The moderator, who decides whether to grant selling rights or publish a product version, and the delivery partner, which carries the parcel, are supporting actors. UC01 and UC02 both include “Approve or reject submission”, where the moderator is linked. UC07 includes “Book and track shipment”, where the delivery partner is linked. UC04 includes “Check batch and available quantity”.

## Buyer shopping, payment and complaints

Buyer side. The buyer is the primary actor: they search, place an order, pay, track it and raise a complaint. UC06 includes “Process payment transaction”, where the payment gateway is linked. UC09 includes “Handle complaint case”, where support staff are linked; “Provide seller explanation” extends that case when support staff need the seller's side, and the seller is linked there. UC05 includes “Check batch and available quantity”, and “Filter by dietary preference” extends UC03.

## Relationships between use cases

All «include» and «extend» relationships are drawn inside the use case diagrams above and below, next to their base use case. «include» points from the base use case to a step it always performs. Six use cases are included: “Check batch and available quantity” (UC04, UC05), “Approve or reject submission” (UC01, UC02), “Process payment transaction” (UC06, UC15), “Book and track shipment” (UC07), “Get delivery fee quote” (UC12) and “Handle complaint case” (UC09). A supporting actor connects to the included use case where it provides its service, so its line never meets the primary actor's goal directly.

«extend» points from the extension to the base use case and runs only when the condition at the base's extension point holds. Four use cases extend others: “Filter by dietary preference” extends UC03 only when the buyer selects a dietary mode (Vegan or Non-vegan) or ticks ingredients to avoid; “Provide seller explanation” extends “Handle complaint case” when support staff need the seller's side; “Cancel waybill” extends UC13 when a waybill has already been created; and “Escalate to the administrator” extends UC15 and UC16 when a case goes beyond support authority.

## Use case specifications · UC01 and UC02

### UC01 · Register as a seller

Actors — Primary: seller. Supporting: moderator, who reviews the profile.

Preconditions — The seller has identification details and documents to submit.

Main flow — 1. The seller enters the name, address and contact person, chooses the product categories to sell and uploads the documents those categories require. 2. The marketplace saves a version pending review. 3. The moderator checks the documents against the criteria. 4. The marketplace re-checks the version and the moderator's rights, records the decision maker, time and reason, then notifies the seller of the result.

Alternative flows — Missing documents → the moderator lists the items to add and the seller resubmits. If the profile has changed, the moderator reviews the current version. If rejected, the marketplace sends the reason. The marketplace reminds both the seller and the moderator when a document is about to expire or a review date is due.

Postconditions — The profile has a status and a review history. Selling rights are granted only when approved, and only in the categories the moderator granted.

### UC02 · Review products | FR-014

Actors — Primary: seller, who submits the product file. Supporting: moderator, who decides.

Preconditions — The shop still holds selling rights, and the seller has packaging and label photos ready to upload.

Main flow — 1. The seller creates a draft under the shop and enters the name, category, pack size, price, quantity, storage instructions, ingredients and label photos. 2. The seller declares the vegetarian type and marks egg, milk, honey and other ingredients to avoid as present, may contain, absent or unknown (“may contain” copies the cross-contamination warning on the label). 3. The marketplace uses OCR to read the label, compares it with the declaration and attaches the documents to the correct version. 4. The moderator views the original photos and decides. The marketplace re-checks rights, shop status and the version before recording the result.

Alternative flows — Blurry photo or missing evidence → request more information. Declared vegan but the label shows milk powder → flag the conflict for the moderator. Edited ingredients or other information that affects the approval → create a version pending re-review. Decision submitted for an outdated version → ask the moderator to open the current version.

Postconditions — Only an approved, still-valid version is published.

## Use case specifications · UC03 and UC04

### UC03 · Search products | FR-018

Actors — Primary: buyer.

Preconditions — The marketplace has a catalogue and image data to search.

Main flow — 1. The buyer enters a keyword or name, selects a category or uploads a photo. 2. The marketplace finds and ranks candidates. 3. The marketplace filters by selling rights, version and batch. 4. The buyer can sort by ascending or descending price while keeping the filters. The detail page shows ingredients, price, expiry date, storage instructions and the content the marketplace has verified.

Extension point — Dietary preference (after step 2). If the buyer selects a dietary mode or ticks ingredients to avoid, “Filter by dietary preference” applies; the two can be combined. Vegan mode shows only products with no egg, milk or honey: a product whose status for any of these is “present” or “unknown” is excluded, and “may contain” is shown with a warning. Non-vegan mode also shows vegetarian products that contain egg, milk or honey. For each ingredient the buyer ticks to avoid (for example garlic, onion or peanut), only products whose status for it is “absent” are shown; “may contain” and “unknown” are excluded.

Alternative flows — A photo without a barcode is still searched by packaging. If only the appearance matches, the result is labelled “Visually similar”. If the list is empty, the buyer sees a “no products found” message and can edit the query.

Postconditions — The buyer receives a matching list or a “no products found” message.

### UC04 · Update price and batch

Actors — Primary: seller.

Preconditions — The seller has permission to edit the shop's products.

Main flow — 1. Enter the price, batch code, expiry date and quantity. 2. The marketplace checks permissions, batch data and reserved quantities. 3. The marketplace saves and reports the result.

Alternative flows — Expired or locked batches are excluded from the sellable quantity. Quantities reserved for other orders are deducted from the available quantity. Invalid input → the marketplace names the fields to correct.

Postconditions — A valid price and the available quantity are updated, with a change history.

## Use case specifications · UC05 and UC06

### UC05 · Place an order

Actors — Primary: buyer.

Preconditions — The cart has products and a delivery address.

Main flow — 1. The buyer sees the goods total, the delivery fee for each shop and the grand total for exactly this cart and address. 2. When the buyer confirms, the marketplace re-checks the fee quote, prices, selling rights, approved version, batch expiry and available quantity. 3. The marketplace creates one order per shop, stores the details as at the time of purchase and reserves the quantities within the same confirmation. 4. The buyer chooses the payment method: online (UC06) or cash on delivery (COD), which the delivery partner collects on delivery.

Alternative flows — Price changed → confirm again. Out of stock → edit the cart. The same request submitted again → return the order already created.

Postconditions — Each shop has an order code and a reserved quantity.

### UC06 · Pay online

Actors — Primary: buyer. Supporting: payment gateway.

Preconditions — An order with payment method ONLINE exists with the amount to be collected. A COD order does not use this use case.

Main flow — 1. The marketplace sends the payment request. 2. The buyer completes the payment on the gateway page. 3. The gateway processes the transaction. 4. The marketplace matches the reference code and amount. 5. The marketplace updates the order.

Alternative flows — No confirmation yet → await reconciliation. Duplicate response → record it once. Payment arrives after the order was cancelled → keep the cancelled status and open a refund review case. If the demo uses simulated data, the marketplace clearly labels the simulated source.

Postconditions — The status reflects a verified result or a pending one.

## Use case specifications · UC07 and UC08

### UC07 · Process order delivery

Actors — Primary: seller. Supporting: delivery partner.

Preconditions — The order belongs to the shop and is eligible for processing.

Main flow — 1. The shop accepts the order and prepares the goods. 2. The marketplace requests a waybill. 3. The partner provides the code, status milestones and timestamps. 4. The marketplace matches them to the correct order, stores the update source and notifies the relevant recipients.

Alternative flows — The shop rejects the order → record the reason and evaluate cancellation by status (UC13). Failed delivery → record an incident milestone. If data is entered manually instead of coming from the partner, the seller enters the milestone and timestamp, and the source is recorded as “entered by seller”.

Postconditions — The order has a fulfilment status and a shipping history.

### UC08 · Track an order

Actors — Primary: buyer.

Preconditions — The buyer has permission to view the order.

Main flow — 1. Select an order. 2. The marketplace reads the reconciled payment and shipping status. 3. Display the latest milestone.

Alternative flows — The partner has not updated yet → keep the latest confirmed milestone.

Postconditions — The buyer sees the progress of the correct order.

## Use case specifications · UC09 and UC10

### UC09 · Resolve a complaint

Actors — Primary: buyer. Supporting: support staff, who handles the case, and the seller, who gives an explanation when asked.

Preconditions — There is a related order or product and a complaint.

Main flow — 1. The buyer submits the complaint, order code and evidence, and receives a tracking code. 2. Support staff look up related orders and complaints from the seller or product record. 3. When needed, the seller explains. 4. Support staff store the explanation, the verification result and the resolution. 5. The marketplace notifies each party of the part of the result they are allowed to see.

Alternative flows — Missing evidence → request more and keep the case open. Beyond support authority → escalate to the administrator. An approved refund is tracked until its outcome (UC15). When there is evidence about a product or batch, the authorised person decides on measures and traces the affected orders (UC16).

Postconditions — The case has a result or a named owner for the next step.

### UC10 · Administer and view reports

Actors — Primary: the administrator views operational reports; the moderator and support staff follow the work queues within their permissions.

Preconditions — The account has permission for the requested data scope.

Main flow — 1. The person in charge views profiles pending review, documents about to expire or due for review, and open complaints. 2. The administrator chooses a period to see the number of orders, value of goods sold, cancelled orders and refunds. 3. For each shop, the marketplace shows on-time delivery, seller-caused cancellations and verified complaints.

Alternative flows — On-time delivery is calculated only for orders that have both a promised and an actual delivery milestone, and the denominator is shown. Missing data is stated clearly. Pending payment results are presented separately in the totals. The administrator can open permission management or act on selling rights through UC17–UC18.

Postconditions — The report reflects the selected scope, and management decisions are traceable.

## Accounts, cart and after-purchase rights

UC12 includes “Get delivery fee quote”, and “Cancel waybill” extends UC13 when a waybill has already been created; the delivery partner is linked to both of these, not to the buyer's goals. A quote belongs to one specific cart and address. Quantities are reserved only when the order is placed successfully.

## Refunds, product safety and administration

Support staff are the primary actor for refunds and problem products. UC15 includes “Process payment transaction”, the same use case UC06 includes, where the payment gateway returns the refund result. “Escalate to the administrator” extends both UC15 and UC16 when a case goes beyond support authority, and the administrator is linked there. The buyer only receives the refund result, so it is offstage and is not drawn.

Administration. The administrator, the moderator and the support staff are all primary actors. The administrator views reports, manages permissions and review criteria, and suspends or restores selling rights; the moderator and support staff follow their own work queues in UC10. The seller only receives the result of UC18, so it is offstage and is not drawn.

## Buyer account and cart

### UC11 · Manage account and addresses

Actors — Primary: buyer.

Preconditions — The buyer provides registration details or is authenticated to edit their own profile.

Main flow — 1. The buyer enters or updates account, contact and delivery address details. 2. The marketplace checks required fields and ownership. 3. The marketplace saves and displays the updated data.

Alternative flows — Missing information → name the fields to correct. Access to another person's profile → deny.

Postconditions — The new address can be selected for the next order. Confirmed orders keep the details as at the time of purchase.

### UC12 · Edit cart and view per-shop quotes

Actors — Primary: buyer. Supporting: delivery partner, which quotes delivery fees when needed.

Preconditions — The buyer selects a product in the catalogue.

Main flow — 1. Add or remove products or change quantities. 2. Choose an address. 3. The marketplace calculates the goods total and gets the delivery fee for each shop. 4. The buyer sees each shop's fee and the total to pay before confirming.

Alternative flows — Cart or address changed → recalculate. No fee for the current session yet → show “awaiting fee quote”. Empty cart → cannot place an order yet.

Postconditions — The cart and the quote session are saved. The goods remain available until the marketplace confirms the order in UC05.

## Order cancellation and post-purchase reviews

### UC13 · Request order cancellation

Actors — Primary: buyer, who requests cancellation. Supporting: delivery partner, which confirms waybill cancellation when needed. A seller's rejection of an order enters this flow through UC07.

Preconditions — A shop order exists and the requester has rights over it.

Main flow — 1. The marketplace reads the order, payment and handover status and the cancellation policy. 2. When eligible, the marketplace records the cancellation, releases the reserved quantity exactly once and reports the result. 3. If payment was collected, it opens a refund review case.

Alternative flows — Waiting for the partner to confirm cancellation → keep the reserved quantity and show the buyer a “cancellation pending” status. If the partner refuses or the status does not allow cancellation, keep the valid status and return the reason. Payment arrives after cancellation → reconcile, then open a refund case.

Postconditions — The order has a cancellation result or a clear pending status. The refund is tracked separately once approved.

### UC14 · Review a purchased product

Actors — Primary: buyer.

Preconditions — The buyer is logged in and selects a product from one of their orders.

Main flow — 1. Submit a review for a product in the order. 2. The marketplace checks the order owner, the order line and completed status. 3. Save the review, linked to an eligible purchase.

Alternative flows — Order not completed, wrong buyer or wrong product → reject and state the reason.

Postconditions — A valid review is linked to its transaction. The public display protects the buyer's personal information.

## Refunds and handling problem products

### UC15 · Track approved refunds

Actors — Primary: support staff. Supporting: payment gateway, and the administrator when the case goes beyond support authority. Offstage: buyer, who receives the refund result.

Preconditions — A valid refund decision exists, and the order and amount actually collected can be matched.

Main flow — 1. Check the amount collected, already refunded and being refunded. 2. Create the request with a reference code. 3. The gateway processes it. 4. The marketplace matches the source, code and amount, updates the case and notifies the buyer.

Alternative flows — No result yet → await reconciliation. Wrong code or amount → needs checking. Failed → store the result and follow up. Duplicate response → record it only once.

Postconditions — The case shows the amount and status of the correct order. Only a verified successful result counts as refunded.

### UC16 · Handle a problem product or batch

Actors — Primary: authorised support staff. Supporting: administrator, who decides when the case goes beyond support authority.

Preconditions — There is a case, evidence and the related product code, version or batch.

Main flow — 1. Look up the case, explanations and related orders. 2. The authorised person checks the evidence, batch code and the seller's explanation, and chooses a measure. 3. The marketplace hides the product or locks the exact batch. 4. The marketplace traces orders containing the affected product or batch, stores the evidence and notifies people according to their permissions.

Alternative flows — The problem concerns ingredients or the vegetarian declaration → compare the declaration with the label photos and the evidence before choosing a measure. Insufficient evidence → continue verifying. Beyond support authority → escalate to the administrator. A single complaint is not enough to conclude a violation.

Postconditions — The restricted scope, decision maker, time, reason and orders to follow up are all traceable.

## Permissions, review criteria and selling rights

### UC17 · Manage permissions and review criteria

Actors — Primary: administrator.

Preconditions — The account is authorised to change the selected permission group or rule.

Main flow — 1. Select a user group to grant or revoke permissions, or select a product category to edit the required documents and checks. 2. State the reason. 3. The marketplace checks permissions and the current version, and saves the change with its history.

Alternative flows — Not authorised → deny. Configuration has changed → reopen the current version and review again.

Postconditions — The new permissions or criteria take effect. The editor, time and reason are traceable.

### UC18 · Suspend or restore selling rights

Actors — Primary: administrator. Offstage: seller, who receives the result.

Preconditions — There is a seller profile, grounds for action and a decision maker with sufficient authority.

Main flow — 1. Select the seller and view the profile. 2. Choose to suspend or restore and enter the reason. 3. The marketplace checks the grounds and the profile's validity, saves the decision and notifies the seller.

Alternative flows — Profile not yet eligible for restoration → keep it suspended and list what must be added. Insufficient authority → refuse the change. A mandatory document expires → the marketplace temporarily suspends selling rights automatically and notifies the seller and the administrator; selling resumes once a valid document is approved. A permanent suspension is never automatic: only the administrator decides it here.

Postconditions — Selling rights have a clear status and history. Search and ordering use the new status.

## Functional requirement traceability · 01–20

FR-001   Account   ·   UC11   ·   DFD 1

FR-002   Seller profile   ·   UC01   ·   DFD 1

FR-003   Documents per profile   ·   UC01, UC02   ·   DFD 1–2

FR-004   Catalogue per seller   ·   UC02   ·   DFD 2

FR-005   Look up orders and complaints   ·   UC09   ·   DFD 6

FR-006   Submit profile   ·   UC01   ·   DFD 1

FR-007   Supplement profile   ·   UC01   ·   DFD 1

FR-008   Review decision   ·   UC01   ·   DFD 1

FR-009   Expiry and review reminders   ·   UC01, UC10   ·   DFD 1, 7

FR-010   Suspend or restore selling   ·   UC18   ·   DFD 7

FR-011   Configure criteria   ·   UC17   ·   DFD 7

FR-012   Product draft   ·   UC02   ·   DFD 2

FR-013   Declare ingredients   ·   UC02   ·   DFD 2

FR-014   Approve product   ·   UC02   ·   DFD 2

FR-015   Purchase eligibility   ·   UC02, UC03, UC05   ·   DFD 2–4

FR-016   Re-review changes   ·   UC02   ·   DFD 2

FR-017   Stock by batch   ·   UC04   ·   DFD 2

FR-018   Search the catalogue   ·   UC03   ·   DFD 3

FR-019   Ingredient filter   ·   UC03   ·   DFD 3

FR-020   View details   ·   UC03   ·   DFD 3

## Functional requirement traceability · 21–40

FR-021   Sort by price   ·   UC03   ·   DFD 3

FR-022   Edit cart   ·   UC12   ·   DFD 4

FR-023   Fees and total   ·   UC12, UC05   ·   DFD 4–5

FR-024   Confirm order per shop   ·   UC05   ·   DFD 4

FR-025   Track order   ·   UC08   ·   DFD 4

FR-026   Cancel and release reservation   ·   UC13   ·   DFD 4

FR-027   Payment status   ·   UC06   ·   DFD 5

FR-028   Shop accepts or rejects   ·   UC07   ·   DFD 4

FR-029   Delivery updates   ·   UC07   ·   DFD 5

FR-030   Notifications by recipient   ·   UC01, UC07, UC09   ·   DFD 1, 4, 6

FR-031   Verified-purchase reviews   ·   UC14   ·   DFD 6

FR-032   Track complaints   ·   UC09   ·   DFD 6

FR-033   Store explanations   ·   UC09   ·   DFD 6

FR-034   Track refunds   ·   UC09, UC15   ·   DFD 5–6

FR-035   Lock batch and trace orders   ·   UC16   ·   DFD 6

FR-036   Track pending work   ·   UC10   ·   DFD 7

FR-037   Periodic reports   ·   UC10   ·   DFD 7

FR-038   Per-shop metrics   ·   UC10   ·   DFD 7

FR-039   Grant or revoke permissions   ·   UC17   ·   DFD 7

FR-040   Activity history   ·   UC01, UC02, UC16–UC18   ·   DFD 1, 2, 6, 7

The 18 non-functional requirements in the FR & NFR table are criteria for evaluating the implementation, covering speed, security, recoverability and other quality attributes. The diagrams above describe business behaviour.
