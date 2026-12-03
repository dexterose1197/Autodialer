# AutoDialer roadmap

## Simulated MVP

- Local FastAPI UI, persistent SQLite queue, immutable workflow revisions, manual review and audit trail.
- Synthetic IVR prompts, actual local Faster Whisper transcription, fixture-transcript demo and auditable import/export.
- Windows x64 build and per-user installer. Android browser access over a trusted private network and a self-contained synthetic walkthrough.

## Verification

- Linux with Python 3.12 and Chromium. All 30 tests passed, including real offline Faster Whisper transcription, abrupt subprocess termination and replay, pause/resume during processing, workflow snapshots, review persistence, and CSV/TXT/XLSX round trips. At a 390-pixel viewport, Chromium exercised the paired web app and opened the standalone file offline with JavaScript enabled and disabled.
- Faster Whisper 1.2.1 relies on an audio API removed by PyAV 19. The ASR extra pins PyAV below 19 and the real-model integration test covers the decoding path.
- A 10,000-record XLSX export and reimport completed in 1.27 seconds in the build workspace.
- Wine 11 exercised the Windows x64 installer, offline transcription of the synthetic demo, and uninstall while preserving SQLite data. The Wine test used a flat OpenMP topology with affinity disabled because Wine lacks a NUMA function used by the packaged library.
- GitHub Actions runs the Python test matrix and the offline transcription and browser tests on pushes. A separate workflow builds and smoke-tests the Windows installer.

## Release and production gates

- A signed installer and physical Windows/Android acceptance check are release follow-ups. The native Windows GitHub Actions workflow verifies install, demo transcription and uninstall when run on a repository runner.
- The simulator supports one verification menu and English fixtures. Expand the workflow representation when another authorized menu or language is available.
- Before any live implementation, establish documented authorization for destinations and recording, a supported provider, explicit per-destination and global limits, a credential storage plan, and a provider-specific idempotency/reconciliation design. Add tests that verify the limits and stop behavior before enabling any live transfer.
- Keep unrestricted LAN or remote access outside this MVP. Any broader deployment requires a transport-security and user-authentication design.

## EC2 synthetic pilot

- Implemented a separate pilot database, fixed review outcomes, the Android browser flow, and an offline Linux release bundle. The pilot API rejects imports, workflow edits, free-text reviews, and attempts to start with a local database.
- All 34 tests passed with the offline model and Chromium. Locally verified the package hashes, fresh offline install, real Faster Whisper transcription, automatic recovery from an unhealthy deployment, and manual rollback. Static checks passed for CloudFormation and GitHub Actions.
- The headless Ubuntu template defaults to `t3.small`. The local speech test peaked at 239 MiB for the transcription process. AWS Core authenticated successfully, and EC2 and CloudFormation returned `OptInRequired`, blocking provisioning. GitHub repository access is enabled. Tailscale enrollment is pending. The live stack, Actions deployment and rollback, and a physical Android check are still unverified.

## Card-free synthetic testing

- The GitHub Codespaces configuration starts the synthetic pilot with pinned dependencies and the offline model. Android Chrome uses the private forwarded port. The same Codespace retains its SQLite data when restarted.
- A clean local startup verified dependency installation, model checksum verification, real transcription, repeat startup, and SQLite persistence after restart. All 35 tests passed. The owner confirmed that the hosted demo runs on Android. The remaining Android checks cover recording playback, saving a review, CSV export, and retaining the review after restarting the same Codespace.

## First authorized live test

Keep Codespaces on synthetic data. Plan the first real call on a trusted local host with a test IVR the owner controls or has explicit permission to call and record. Record the authorized scope and choose a provider that supports the required call, DTMF, and recording operations before adding a provider adapter.

- Agree on the destination, permitted test window, and per-destination and global limits. The proposed first test is one manually started attempt to one approved destination, with a 60-second call limit and automatic retries disabled.
- Define the expected menu sequence and the response the test should verify. Agree on who can access the recording and transcript and how long they will be kept.
- Demonstrate that the adapter rejects other destinations, enforces the limits, and prevents new calls after pause. If a process stops with a call in flight, reconcile with the provider before releasing the record. Keep uncertain calls for manual review.
- Complete the Android synthetic acceptance check before deciding whether to run the live smoke test. Confirm recording playback, a saved review, CSV export, and persistence after a Codespace stop and resume.

- Manual sandbox calls can open Google Voice in a separate browser tab. The audit log stores the operator's selected outcome and optional elapsed time. Google Voice web calling on physical Android still needs a check.
