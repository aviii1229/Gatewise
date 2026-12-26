# Architecture and database

## Data path

Two OpenCV capture threads feed latest-frame slots to one vision worker. The worker uses YOLOX Tiny person detection, YuNet face detection, landmark alignment and SFace embeddings. Each detector runs locally through OpenCV DNN. CPU inference avoids a mandatory GPU runtime. Low brightness triggers local contrast enhancement. The detector ignores ambiguous faces shared by overlapping upper-body regions and rejects small, blurry or poorly oriented faces for matching.

A Hungarian assignment links boxes using predicted motion, overlap, displacement and available facial similarity. A track needs two observations on its starting side and two on the opposite side outside a 2.8% boundary band. Track memory expires after a gap of 1.1 seconds. The anchor is the bottom center of the box. Each camera maps motion to the physical entry or exit direction.

Fusion holds observations for the configured interval. It pairs opposite cameras by direction, time and aligned lane position within 28% of the frame. Each candidate is consumed at most once. A close tie, missing second view, identity conflict or unstable track creates a review item. Only the expected front view can propose the identity. This avoids assuming that a rear view is a usable face. It also means a failed camera can halt automatic counting. The pairing is a heuristic and has no physical depth calibration.

The active gallery contains normalized float32 embeddings. A cosine score at least 0.60 and at least 0.08 above the next candidate permits automatic reuse by default. A score below the smaller of 0.30 and the threshold minus margin permits a new entry ID. An empty gallery permits initial enrollment. Scores between these cutoffs, ambiguous candidates, unavailable faces and unmatched exits go to review. Scores are similarities, not probabilities. The model has no anti-spoofing or independent liveness check.

## State and persistence

The encrypted SQLite database uses SQLCipher with a 256-bit key, secure deletion and in-memory temporary storage. The Python process serializes transactions with a reentrant lock and BEGIN IMMEDIATE. Foreign keys, a single-active-shift index and a one-open-visit index enforce consistency. Times are epoch seconds and durations use elapsed seconds, including overnight shifts.

| Table | Purpose and lifecycle |
|---|---|
| config | Mode guard and camera, schedule, thresholds, retention and channel settings |
| auth | Hashed random session tokens, role and absolute expiry |
| shifts | Start, cutoff, actual close, time zone and opening count |
| people | Composite shift and ID key, face crop and embedding |
| visits | Individual intervals, observation source and match scores, cascade on person deletion |
| seen | Per-shift crossing keys for idempotent ingestion |
| alerts | Unresolved and reviewed observations, minimal last-known state on closure |
| reports | Unique shift and type pair, PDF and CSV bytes, message summary |
| deliveries | Unique report and channel pair, attempt state, retry time, receipt, expiring token and content |
| audit | Minimal actor, action and timestamp, with no biometric content |

The active shift is durable. Camera tracks and undecided pairings are volatile. A restart raises a gap warning when cameras are configured. The UI polls state every three seconds, refreshes active previews about four times per second and advances timers locally. The worker drops obsolete frames to control latency. A recorded file is played at its nominal rate and may also lose frames under load.

## Closure and recovery

The scheduler checks the daily cutoff every two seconds. It seals the old shift, builds both reports, creates per-channel outbox rows and opens the next shift in one transaction. Rendering temporarily holds the database lock. A separate notifier claims work, sends outside that lock and writes the delivery result. Dashboard delivery means insertion into the restricted report inbox. External channels require a carrier delivery receipt or an explicit recipient confirmation. Links expire and are renewed for unconfirmed messages. A failed send backs off from 30 seconds up to one hour. An interrupted in-flight send waits for its receipt window before retrying.

The queue prevents normal double submission and stops retrying delivered rows. A lost provider response can still cause duplicate messages. No external exactly-once guarantee is assumed. The previous shift stays segregated when deliveries fail. Both reports must succeed on every selected channel before normal deletion. Time-limited biometric minimization still removes operational photos and embeddings at their configured ceiling. Review metadata remains temporarily and the reports retain authorized photos. Shift deletion cascades to reports and deliveries after retention. No application-created video recordings or face files exist outside the database. Source recordings, browser downloads, carrier copies and infrastructure backups require separate controls.

## Scale boundary

This is a single-node deployment for one doorway. All state for the current shift is read by the dashboard and gallery search is linear. The application has no cross-site replication, external queue or active failover. Use separate instances with separate data directories for independent entrances. Combining counts across multiple entrances requires a shared identity and event design. Avoid launching more workers against the same camera pair. Test long shifts and expected traffic before sizing a machine.
