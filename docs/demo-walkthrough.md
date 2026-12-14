# SupplyGuard AI | Five-minute demo

**Can an order need attention before it is overdue?** Follow one purchase order from a dashboard signal to a buyer's next action.

## Before you present

- Sign in at [SupplyGuard AI](http://127.0.0.1:3000/login) before sharing the app window. Keep these notes on a second screen. Any signed-in role can follow the main walkthrough. It only reads records and downloads a local CSV.
- Open [Analytics](http://127.0.0.1:3000/analytics?source=synthetic), select **Synthetic only** and click **Refresh**. Open [Disruptions](http://127.0.0.1:3000/disruptions) in a second tab only if the workspace is safe to share. That page can include operational records.
- Rehearse with **SYN-PO-001**. The figures below came from the local synthetic records on 13 December 2026. If they change, use the screen values and choose a current incomplete schedule. If none exists, present this as a dated example.

## 0:00–0:35 | Ask the audience

**Show** [Analytics](http://127.0.0.1:3000/analytics?source=synthetic) → **Synthetic only**. Point to **Open orders** and **Overdue**. Pause before revealing **Missing due date**.

**Say** “Imagine you're the buyer starting your morning. You have two open orders and zero overdue. Would you move on? Take a look at the next number. Both orders are missing a due date. We can't tell whether either shipment is on time.”

## 0:35–1:20 | Find the order that deserves the first call

**Show** Point to **Full value of open orders**, then click the **Orders** card. Check that **Synthetic only** carried over. Compare **Total**, **Currency** and **Schedule**.

**Say** “Together these orders are worth 403 dollars and 64 cents. The first one I want to investigate is SYN-PO-001. It's worth 353 dollars and 64 cents. The other is 50 dollars. If I have time for one supplier call, I'm starting with the larger order. These figures are order values. We haven't established any loss.”

## 1:20–2:05 | Give the buyer a precise handoff

**Show** In [Orders report](http://127.0.0.1:3000/reports?section=orders&source=synthetic), type **SYN-PO-001** in **Search report**. Click **Download CSV (1)**. Check the downloaded row privately or open it in a clean text editor. Clear the search.

**Say** “I can trace the total to Synthetic North Components. The order is confirmed, but the schedule says ‘No due date.’ The export respects my filter, so the buyer gets one row with the order number, supplier, amount and schedule. Nothing has been sent to the supplier.”

## 2:05–2:55 | Check the evidence

**Show** Change the report dropdown to **Disruptions**. Find **SYN-PO-001**, **Incomplete schedule** and **Review**. In the separate **Disruptions** workspace, select the same reference and point to the missing delivery date and warehouse. Return to Reports.

**Say** “Here's why the order surfaced. We need a delivery date and a receiving warehouse. The system can flag those gaps directly from the order. It can't infer a late shipment from a blank date. My question to the supplier is simple. When will this arrive, and which warehouse should expect it?”

## 2:55–3:40 | Check stock and supplier context

**Show** Select **Inventory** in Reports. Find **Synthetic Mounting Bracket**. Point to **On hand**, **Reserved**, **Available** and **Risk**. Then select **Suppliers** and find **Synthetic North Components**.

**Say** “At the east warehouse, 80 brackets are on hand. Ten are reserved, leaving 70 available. The risk field says ‘Unassessed’ because stock thresholds haven't been configured. Before promising coverage, I'd check those thresholds. North is active, but its capacity is blank, so I'd confirm that too.”

## 3:40–4:25 | Show what has actually happened

**Show** Select **Negotiations**, then **Agent activity** in the report dropdown. With the original sample, both show **No matching records**. If populated, point to the recorded decision or provider instead.

**Say** “We've found an issue. Has anyone acted on it? Here we have no saved negotiation drafts or agent steps for this selection. When a manager runs a review, we can see which steps ran and which provider handled them. A draft approval records an internal decision. Supplier acceptance still needs separate confirmation.”

## 4:25–5:00 | Close with a decision

**Show** Click **View analytics**. Return to **Missing due date**. Keep the synthetic filter on. Pause for questions.

**Say** “We started with zero overdue orders. Now we have a specific action. Call North about SYN-PO-001, confirm the delivery date and warehouse, and follow up on the second order. That's what SupplyGuard adds to the morning review. It shows where the data is incomplete and gives the buyer the evidence to act. What would you check before making that call?”

## Optional extra minute | Run an agent review

Only use an authorized demo database with a **Procurement Manager** or **Administrator** account. **Run analysis** saves a review and may use Groq if configured. Skip this step for a read-only demo.

1. Open **Disruptions** → **SYN-PO-001** → **Run analysis**. If already analyzed, show the existing review.
2. Point out **Triage**, **Impact** and **Recommendation**. Read the displayed provider. If it says **Local fallback**, explain that local rules and guidance are in use. Leave approval and rejection untouched.
3. Open [Agent activity report](http://127.0.0.1:3000/reports?section=agent-activity&source=synthetic) and click **Refresh**. Match the review to its saved steps. One review can generate several rows.

**Say** “The review gives the buyer a recommendation and a record of how it was produced. The buyer still decides what to do. We haven't changed the order or contacted a supplier.”

## If you have only 30 seconds

“Two open orders. Zero overdue. Both are missing delivery dates. Watch what happens when I open Orders and filter for SYN-PO-001. Here's the supplier, the 353-dollar-and-64-cent order and the missing schedule. I can export just that row. Now the buyer knows exactly whom to call and what to confirm.”

## Presenter backup

- **Empty report?** Check **Synthetic only**, clear the search and click **Refresh**. Empty workflow reports are expected before someone saves a review or draft.
- **Can't see negotiation details?** Analysts see counts by source and decision. Use a manager account only if authorized.
- **Is this a prediction?** Missing schedules and overdue dates are deterministic checks. No delay probability is calculated.
- **Is this live?** Each page reads the database when loaded or refreshed. The demo rows are synthetic. The historical SCMS dataset does not feed these totals.
- **App unavailable?** Use the printed walkthrough. The earlier test screenshots in outputs/analytics.png, outputs/reports.png and outputs/activity-mobile.png came from a separate test database with extra suppliers and activity. Identify them as test examples.
