# Gatewise

[Windows 10/11 x64 preview and installer build](windows/README.md) · [Desktop setup instructions](windows/Windows.txt)

Gatewise is a local, single-entrance attendance and occupancy application. Two oppositely oriented cameras observe people crossing the same physical threshold. The server associates the two tracks, uses the front-facing view to match a temporary ID and stores visits in an encrypted, shift-scoped ledger.

**Deployment status** — Working software for a supervised pilot. Calibrate and validate on authorized site footage before operational use. A recorded visit cannot prove physical presence. Never use the dashboard alone for an emergency headcount, payroll deductions, discipline or access denial.

![Synthetic dashboard](docs/dashboard.png)

## Run the demo

On Linux x86-64 with Python 3.12, venv, sha256sum and internet access for package installation, run these commands from the extracted folder.

```sh
./install.sh
./run.sh
```

Open [the dashboard](http://127.0.0.1:3000). All three ONNX models, UI assets and the replay are bundled. Runtime inference is local. If using Docker with Compose 2.24 or newer, use `docker compose up --build -d` in a fresh checkout. The default port binds to loopback. See the [deployment guide](docs/ADMIN.md) for TLS and live mode.

Demo mode is intentionally unauthenticated. It uses only synthetic stills, simulated observations and a separate database. It rejects external sends and real cameras. Keep it private.

1. Open **People**, select a temporary ID and compare completed durations with the running timer.
2. In **Cameras**, choose **Run crossing replay**. Two generated views show a group, opposing traffic, a repeat arrival and an approach that reverses. Scripted boxes and vectors exercise the real tracker, pairing and ledger in a separate memory database. This replay bypasses pixel detection.
3. Select an alert. Investigate the evidence and resolve it or associate a verified observation with an ID. Use **Export report** for interim PDF or CSV files.
4. Under **Current shift**, choose **End shift now**. The dashboard inbox receives two messages. Open visits become uncertain, then operational rows are removed after delivery. Use **Load sample visits** on a fresh demo shift to repeat.

## Documentation and examples

- [Operator guide](docs/USER.md) covers visits, alert handling and exports.
- [Administrator guide](docs/ADMIN.md) covers installation, camera geometry, retention, delivery and privacy.
- [Architecture](docs/ARCHITECTURE.md) explains transaction boundaries, storage and failure modes. The actual schema is in [schema.sql](schema.sql).
- [Validation](docs/VALIDATION.md) covers measured performance, tests and a site acceptance protocol.
- [Attendance PDF](docs/sample/attendance.pdf) and [CSV](docs/sample/attendance.csv) contain synthetic people.
- [Exception PDF](docs/sample/exceptions.pdf) and [CSV](docs/sample/exceptions.csv) contain the unresolved subset at close.
- [Dependencies and licensing](docs/DEPENDENCIES.md) identifies the included model and web assets.

## Development

Use one Uvicorn process per entrance. Multiple workers would compete for camera devices and the scheduler. The browser UI is plain JavaScript, HTML and CSS with local Inter and Lucide. No client build service, cloud model or external identity lookup is involved. Use `requirements.lock` for the tested environment and `requirements.txt` for package constraints.

```sh
.venv/bin/python -m pip install pytest
.venv/bin/python -m pytest -q
OPENBLAS_NUM_THREADS=1 .venv/bin/python benchmark.py
```

The tests create disposable encrypted databases and mock outbound providers. The browser test changes demo data. See the validation guide before running it. Rebuild the bundled clip only when changing the deterministic test trajectories, using `.venv/bin/python simulation.py` with FFmpeg and libvpx enabled.
