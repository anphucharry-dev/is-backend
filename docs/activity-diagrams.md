# Activity diagrams AD01–AD10

> Source: Google Doc "Copy of Sàn TMDT cho việc ăn chay", tab "AD01–AD10 (EN)", exported 2026-12-14. Do not edit here; the Doc is the master.

## Diagrams

- ![AD01](img/ad01.png)
- ![AD02](img/ad02.png)
- ![AD03](img/ad03.png)
- ![AD04](img/ad04.png)
- ![AD05](img/ad05.png)
- ![AD06](img/ad06.png)
- ![AD07](img/ad07.png)
- ![AD08](img/ad08.png)
- ![AD09](img/ad09.png)
- ![AD10](img/ad10.png)

## AD01 · Product review

UC02 • DFD 2.0 • FR-014

OCR helps the moderator find the part of the label to check. Before applying any of the three outcomes (approve, reject or request more information), the marketplace re-checks the current version and the operator's rights, then records the decision with the moderator, time and reason before notifying the seller. If the seller resubmits, a new review round starts from the initial node.

## AD02 · Search products by keyword or photo

UC03 • DFD 3.0 • FR-018

A photo of the front of a noodle pack is still enough to find identical packaging. If a code or printed text on the label can be read, the marketplace has extra evidence to identify the exact variant. Dietary filters apply only when the buyer has turned them on (the extension of UC03).

## AD03 · Place an order and pay online

UC05, UC06 • DFD 4.0 and 5.0

The diagram follows the online payment method. If the partner responds late, the buyer's waiting session ends and the marketplace keeps reconciling the transaction. Only a verified result moves the order to paid. Price-change re-confirmation, duplicate submissions and late payments after cancellation are covered in the UC05 and UC06 alternative flows and are outside the scope of this diagram.

## AD04 · Process order delivery

UC07 • DFD 4.0 and 5.0

Each run handles one delivery milestone. When the shop rejects the order, the marketplace evaluates cancellation per AD07. A partner that has not responded and milestones entered manually by the seller are handled in the UC07 alternative flows; in both cases the buyer keeps seeing the last confirmed milestone (UC08). These branches are outside the scope of this diagram.

## AD05 · Resolve a complaint

UC09 • DFD 6.0, escalated to 7.0 when needed

When needed, support staff ask the seller for an explanation and store it with the verification result. Cases beyond support authority are escalated to the administrator. At the end, the buyer and the seller each receive the part of the result relevant to them. An approved refund follows AD08, and locking a batch or hiding a product requires evidence under UC16 and AD09.

## AD06 · Review a seller registration

UC01 • DFD 1.0

Every outcome is recorded with the moderator, time and reason before it is sent to the seller. If more documents are needed, the seller resubmits into the same profile, which starts a new review round from the initial node. Reminders before a document expires or a profile review date is due are covered by UC01 and UC10 and are not drawn here.

## AD07 · Cancel an order and release reserved stock

UC13 • DFD 4.0 and 5.0

If the partner must confirm the waybill cancellation, the order stays pending, the reserved stock is kept and the buyer sees the pending status. If the partner refuses, the order keeps its valid status and the buyer receives the reason. When a seller rejects delivery (AD04), the marketplace enters this flow at “Read order owner…”. A payment that arrives after cancellation keeps the order cancelled and goes to a refund review case (UC06), outside the scope of this diagram.

## AD08 · Reconcile an approved refund

UC15 • DFD 5.0 and 6.0

The refund decision and the money transfer result are two separate events. If no verified result arrives in time, the case stays open as awaiting reconciliation. When the gateway returns a result, the marketplace uses the same reference code to match it and records it exactly once. When the refund goes beyond support authority, the administrator performs the support staff role in this diagram.

## AD09 · Escalate a product or batch case

UC09, UC16 • DFD 6.0 and 7.0

Within their granted authority, support staff send their decision directly to the marketplace; only cases beyond that authority go to the administrator. Whoever decides, the marketplace checks rights and evidence before hiding the product or locking the batch, then sends the results to the right recipients.

## AD10 · Change permissions or review criteria

UC17 • DFD 7.0

Changing permissions for a user group and updating the required documents for a product category are two separate choices, shown by the first decision. The history records what changed, who made the change, when and why.
