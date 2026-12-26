# Operator guide

## Read the overview

**Currently inside** equals the configured opening balance plus confirmed entries minus confirmed exits. **Currently outside** counts temporary IDs whose latest visit ended. **Unique people** counts IDs created this shift. An unknown crossing stays in Alerts until reviewed. A single person could have two IDs after a matching error. The figures are recorded observations and can differ from a physical count.

Select a metric to inspect the corresponding people or events. A nonzero opening balance represents people without new IDs, so the inside list may be shorter than the card count. The small charts trace the shift through twenty time intervals. The camera overlays in demo mode are synthetic. Live mode shows detector boxes, a configured boundary and connection state. A box alone never creates attendance.

**People** filters current records by ID, status and local device time. A time range selects people with a recorded movement in that range. Their totals still cover the whole shift. **Activity** filters movement rows, and its status column reflects the person's latest recorded status. The dashboard and reports show the shift time zone. The time entry controls use the browser's local zone. Set the workstation to the site zone to simplify review.

## Verify a visit

Select a row to open its photograph, temporary ID, visit list, entry and exit counts, confirmed total and ongoing timer. The running total includes open time separately. Only completed entry-to-exit intervals are confirmed. If a person leaves and returns, the gap contributes zero seconds. The same ID number in a later shift may refer to someone else.

An administrator may use **Record entry** or **Record exit** for a verified missing movement. **Edit** fixes an existing time. Clearing an exit reopens the last visit. The server rejects overlapping, future and out-of-order visits. Verify first, especially when processing visitors together. Edits are recorded in the audit log. Avoid attaching an uncertain event to a convenient ID.

## Review exceptions

Open the bell or **Active alerts**. Check the photo, direction, observation time, similarity, last entry and exit, and any independent evidence permitted by site policy.

| Reason | Action |
|---|---|
| Low confidence, identity changed or conflicting views | Check the candidate against authorized observations. Leave open if unclear. |
| Unrecognized face or exit without entry | Investigate obstruction, an opening balance, another door or a missed entry. A REVIEW number is an observation reference. |
| Unpaired crossing or ambiguous pairing | Check both fields of view, timing, lane alignment and camera availability. |
| Duplicate or out-of-order movement | Verify whether a preceding visit needs correction. Never add a second open visit. |
| Missing exit | Treat the person's physical location as unknown. The report excludes the unfinished interval. |
| Occupancy mismatch | Reconcile opening balance, independent count and session history. |
| Connection failure or restart | Check the gap and record only movements you can verify. |

For a current-shift exception, select an existing ID to apply a verified event, or create a new ID for a verified entry. Manually created profiles without an embedding require manual reconciliation on later sightings. **No change to visits** acknowledges an alert without changing occupancy. Leave unresolved alerts open. Closed shifts are read-only. Acknowledging a closed alert clears the queue item while preserving the original report. Refer to the authorized exception PDF for photographs after operational cleanup.

## Reports and account

**Export report** downloads a snapshot without closing the shift. **Reports** filters archived messages by shift. Closing a shift issues separate attendance and exception PDFs and CSV files. Only the PDF carries photographs. A clear exception report confirms reconciliation. The delivery badges show pending, failed, awaiting acknowledgment and delivered channels. Notify the administrator of persistent failures.

Do not forward report links. Follow the site's retention procedure for copies on the workstation or in a recipient mailbox. Sign out in the account menu. If a screen is unattended, lock the workstation immediately. A viewer can inspect people and activities but cannot open camera streams, change settings, modify records or export reports.
