# Administrator guide

## Prepare the site

Use this deployment only after a site-specific legal and privacy review. Identify the controller, lawful purpose, authority for biometric processing, permitted recipients, deletion periods and incident lead. Document consent where required and provide a viable non-biometric option. Offer advance notice before a person enters camera range. Verify the site can honor refusals or withdrawals. The software does not collect individual consent or recognize opt-outs. Do not operate on a shared path where people cannot avoid capture without appropriate authority.

Adapt this notice before posting it at both approaches.

> [Operator] uses two cameras to record doorway crossings and temporary facial identifiers for [purpose]. Processing occurs locally. Authorized [roles] receive photographs and attendance reports. Operational retention is [period] and report retention is [period]. For another route, withdrawal, access, correction or questions, contact [contact] before entering.

Restrict cameras to the doorway, mask unrelated areas in camera firmware and disable audio. Place the server and cameras on protected networks. Use least-privilege stream accounts and encrypted transport where supported. Ordinary RTSP and HTTP can expose credentials and footage. Prefer authenticated encrypted sources, private tunnels or an isolated wired segment. Limit outbound access to approved camera hosts and selected messaging services. OpenCV can follow network sources. Only trusted administrators should have permission to set a source.

## Live setup

Start with a dedicated Linux x86-64 host, recent multicore CPU, 8 GB or more RAM and reliable encrypted storage. This is a starting configuration, not a capacity guarantee. Synchronize clocks. Allow space for reports, temporary data and a backlog during an outage. Protect swap, crash dumps, backups, server logs and the host account.

1. Run `./install.sh` as the service account with Python 3.12 and venv installed. Install the distribution's OpenCV runtime libraries if the import check reports a missing shared library. The install script verifies model checksums.
2. Run `.venv/bin/python configure.py` in a terminal. Choose two different strong passwords. The script refuses to replace an existing configuration or live database. It creates a mode-0600 .env with a new DB_KEY and Argon2id hashes. Keep a protected recovery copy of the key away from the database. Losing it makes existing records unreadable. Never commit credentials or camera URLs.
3. Configure delivery variables in .env using [.env.example](../.env.example) as a reference. Keep hashes single-quoted. Environment variables override the file. Set NOTICE_ACCEPTED=yes only after completing the site review. Live credentials and the demo data store are separate.
4. Start `./run.sh` on loopback behind an HTTPS reverse proxy. The supplied [Caddyfile](../Caddyfile) is a starting point. Replace the example domain and configure a trusted certificate. For direct local TLS, pass `--ssl-certfile /path/site.pem --ssl-keyfile /path/site.key` to run.sh. Live authentication requires secure cookies. Prohibit plaintext external access, use a management VPN, and disable access logs containing /receive/ tokens. Do not expose Uvicorn directly to the public internet. Install a service supervisor with restart on failure.
5. Alternatively, run `docker compose up --build -d` after creating .env. The container runs as UID 11001, uses a named data volume and a read-only recordings mount. Give that UID read and traverse rights for authorized recordings. Add device mappings and the video group for USB devices. Host and container databases reside in different locations. Preserve the named volume and original key across upgrades. Do not run both against the same entrance.
6. Sign in as admin via HTTPS. Viewer access is read-only and still includes sensitive photographs. These are two role accounts. Use a separately authenticated gateway with named accounts and multifactor authentication where individual accountability is required. Default absolute session lifetime is 30 minutes. The login endpoint limits attempts globally. Set upstream request limits and monitor failures. Expiration or sign-out invalidates access, but cannot retract saved documents.

## Calibrate the pair

Use **Cameras → Configure cameras**. Camera 01 sees arriving faces and camera 02 sees departing faces. Both must observe the same crossing. Use distinct USB indices such as 0 and 1, complete network URLs, or two synchronized filenames under recordings/ with mp4, avi, mov or mkv extensions. Both fields must be configured together. A masked field retains its previous value. Clear both to stop monitoring. When using test files, use a separate database and authorized, matching clips that start together. They restart on worker reset, reconfiguration or process restart. They are never automatically deleted. Remove test media according to its own retention policy.

Start with stable, fixed views of the full body and enough space before and after the line. Match the two lines to the same physical threshold or two very close locations. Horizontal boundaries use feet moving up or down. Vertical boundaries use left or right movement. Default front movement is down or right. Reverse that setting if people facing the camera move in the opposite direction. Mirror the second lane axis when left and right swap across views. For a horizontal line the lane coordinate is horizontal. For a vertical line it is vertical.

On first configuration, save the sources, wait for previews and reopen calibration. Aim for sharp, evenly lit faces appreciably larger than the 36-pixel minimum, with the face visible before crossing. Reduce backlighting and avoid overhead angles that obscure faces. The default matching window is two seconds. Measure inter-camera delay with single-person walks and adjust as necessary. A wide window risks pairing unrelated people. A short window raises unpaired alerts. Simultaneous side-by-side traffic may require narrower lanes, better angles or a faster processor.

Test both directions and an approach without crossing. Inspect latency, missed detections and false matches using the [acceptance checklist](VALIDATION.md). A higher threshold reduces some incorrect matches but creates more reviews. Similarities alone cannot establish identity. Coverings, reflections, mobility devices, severe shadows, dense groups, cropped feet, concealed faces, lookalikes and identity changes can defeat the pipeline. There is no independent liveness or tailgating sensor. A stalled USB driver can require a device or process restart. Investigate Offline and Error promptly. Stream retries are automatic. A worker error requires reconfiguration or restart.

## Time and delivery

In Settings select a daily cutoff and IANA zone. The default is 22:00 UTC. A change reschedules the current cutoff. New opening balance and shift display zone apply at the next start. Use early close after setup to start a clean shift with the desired balance. Avoid ambiguous daylight-saving hours. The system supports one daily boundary plus early closures. It does not automatically carry identities across shifts. A person already present at opening has no active face registration. Their unmatched exit needs review.

Dashboard delivery is always enabled. Each additional channel needs a single authorized destination. Set PUBLIC_URL to the externally reachable HTTPS origin without a path, with LINK_HOURS set to a positive integer, default 12. Keep link lifetime shorter than report retention. Restart after changing environment variables, then enable channels in Settings. Acknowledge the restart gap.

| Channel | Required settings and receipt behavior |
|---|---|
| Email | SMTP_HOST, SMTP_PORT, SMTP_FROM and MAIL_TO. STARTTLS is mandatory. Set SMTP_USER and SMTP_PASSWORD if the relay needs authentication. The recipient confirms the link. |
| SMS | TWILIO_SID, TWILIO_TOKEN, TWILIO_FROM and PHONE_TO in E.164 format. Delivery is polled by provider message ID. |
| MMS | Same variables and an MMS-capable sender. Includes a generic notice JPEG and a secure link. The media URL must be reachable by the carrier. |
| WhatsApp Business | WA_VERSION for a supported Graph API version, WA_NUMBER_ID, WA_TOKEN, WA_TO, WA_TEMPLATE and WA_LANGUAGE. Obtain opt-in and an approved template with three text body variables in order for report kind, summary and URL. Explicit link confirmation is required. |
| Teams | TEAMS_WEBHOOK must be an HTTPS workflow accepting a JSON text property. Map it to a private channel for authorized recipients. Link confirmation is required. |

Links are short-lived bearer credentials. Anyone with a link can confirm and retrieve that PDF until expiry. The landing page requires an explicit POST, preventing passive link previews from confirming delivery. Restrict the receiving route through a trusted gateway when stronger identity checks are required. Never log or forward links. Carrier delivery is not proof a human viewed the report. Dashboard delivery is durable inbox placement.

**Delivery failures** remain visible in Reports. Check provider configuration, authorized recipient, certificate chain, quota, carrier reachability, and the public confirmation route. Correct configuration and restart to resume retries. An unconfirmed delivery delays operational cleanup and can retain reports past their nominal expiry. Review outstanding receipts daily. A prolonged outage requires an administrator to restore delivery. There is no silent discard.

## Retention and incident handling

Defaults are 24 hours for operational biometric fields after closure, three days for the review queue and 30 days for delivered reports and audit entries. Successful delivery on all channels removes operational people, visits and seen keys on the next cleanup pass, even if sooner. Remaining alerts keep brief review metadata. Photos are then only available in the authorized reports. Temporary worker memory is discarded at reset. No raw camera clips are written by the application.

Limit retention and access for downloaded PDFs, CSV files, messaging providers and backups independently. SQLCipher and secure deletion do not guarantee physical erasure from snapshots or SSDs. If a credential leaks, isolate the affected host, revoke recipient or provider access, restrict report routes, preserve required incident evidence, and follow site breach procedures. Changing the DB_KEY variable alone cannot re-encrypt an existing database.
