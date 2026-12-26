# Validation and limits

## Observed results

The test host was Linux x86-64 with a two-CPU cgroup quota, an 8 GiB memory limit, Python 3.12.14 and OpenCV 4.14.0. The worker used two OpenCV threads. See [measurements.json](measurements.json) and [initial measurements](initial-measurements.json). These are development checks, not independent validation of real people, venues or imaging conditions.

| Check | Observed result | Interpretation |
|---|---|---|
| Two synthetic stills at original resolution | 4 of 4 foreground pedestrians located, 4 predictions, intersection over union at least 0.50 | Four hand-labeled boxes. A background receptionist was outside the target set. |
| Same-image identity retrieval | 16 of 16 synthetic portraits returned their own highest qualifying match | Gallery compared with resized JPEG re-encodings. No new pose, camera or day was tested. |
| Unrelated portrait pairs | 2 of 240 directional comparisons crossed 0.60, previously 6 of 240 at 0.46 | Pairwise impostor scores. These fixtures informed the threshold and are not a held-out test. |
| Scripted two-view tracks | 4 expected entries, 1 expected exit, correct sequence and IDs, 0 false entries and 0 false exits | Scripted boxes and vectors include an approach and reversal, opposing traffic and reuse of an ID. No pixel inference in this check. |
| Stationary recorded pair | 0 movements from two 12-frame MJPEG clips | The actual detector processed static camera views through the capture loop. |
| Warm 1280 × 720 inference | 79.36 ms median, 87.38 ms p95, 12.61 frames per second combined | 40 calls alternating two synthetic frames. Excludes capture, waiting for the second view, database and dashboard. |
| Resource use | 5.99 CPU seconds during the timed loop, 427.6 MiB peak process RSS | RSS includes model loading, portrait benchmark and image buffers. |

Production detection accuracy, end-to-end latency, group behavior, field false entry or exit rates and cross-camera matching accuracy remain unmeasured. Demo data and the sample reports are synthetic. No real camera, production recipient or live messaging account was supplied. Transport contracts were mocked. A production reverse proxy and site certificate were not provisioned.

## Reproduce

Run the test and benchmark commands in the README. The 20 automated checks include repeat visits totaling eight hours, duplicates, simultaneous traffic, non-crossings, missing exits, uncertain identity, two camera recordings, outage simulation, shift boundaries, scheduled rollover, restart recovery, authentication, authorization, acknowledgement expiry, provider contracts, delivery hold, retry and cleanup. The test client currently reports an httpx deprecation warning.

For browser tests, use an empty disposable DATA_DIR and the bundled demo mode. Use two terminals in the project directory. Install Playwright and Chromium or set CHROMIUM to an installed browser.

```sh
MODE=demo DATA_DIR=$(mktemp -d) PORT=3011 ./run.sh
```

```sh
.venv/bin/python -m pip install playwright
.venv/bin/python tests/browser.py
```

The Chromium check exercises settings, filtering, edits, camera configuration, replay, alert resolution, a PDF download, closure and reseeding. It checks horizontal overflow for five main pages at widths of 360, 390, 768, 1024 and 1440 pixels. A container was built with the host CA trust bundle mounted as a temporary build secret in this environment. With networking disabled at runtime the smoke check loaded the models and rendered both reports.

## Site acceptance protocol

1. Obtain consent and authorization for synchronized reference clips. Choose separate calibration and evaluation recordings with independent people, days and lighting. Include glasses, masks, partial occlusion, slow and fast walkers, pairs, queues, reversals and missed camera intervals. Use anonymous ground truth.
2. Have two reviewers independently label person boxes, physical crossings, direction, true visit pairs and timestamps. Resolve disagreement before evaluating. Freeze camera orientation, model versions and thresholds.
3. Match predictions one-to-one against held-out ground truth using a documented time tolerance. Report event precision, recall, false positives, missed crossings, duplicate IDs, identity switches, false accept and false reject rates, unresolved proportion and duration error. Break down results by condition and relevant groups where lawful.
4. Measure end-to-end delay from physical crossing to visible dashboard update. Report p50 and p95 under peak traffic, frame drop rate, worker CPU and peak memory. Test clock changes, storage pressure, camera unplug and recovery, outage during shift close and restart with outstanding notifications.
5. Confirm both reports reach controlled recipient accounts on every enabled channel. Verify expired links fail, failed delivery holds operational data, normal cleanup occurs, and report retention applies to copies and backups. Obtain security and privacy sign-off before operational use.
