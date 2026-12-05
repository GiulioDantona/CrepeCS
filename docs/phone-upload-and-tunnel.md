# Phone upload (QR code) and Cloudflare Tunnel

How the QR phone upload works, how it runs through a free Cloudflare Tunnel, how long a booklet
photo exists and where, and **who decided what**. Written 2026-12-05 for the prototype refinement.

## How to read the decision tags

Every decision in this document carries one of these tags, so the refinement can scan for what
was chosen on purpose and what still needs a human look:

| Tag | Meaning |
|---|---|
| **[TEAM]** | Actively decided by the team (a requirement or an explicit choice in the discussion). |
| **[CLAUDE → TEAM]** | Proposed by Claude (AI coding assistant), explicitly approved by the team before it was built. |
| **[CLAUDE]** | Decided by Claude on its own while implementing, **not discussed** with the team. Review these first. |
| **[EXISTING]** | Already in the code before 2026-12-05 (earlier commits), unchanged here. |

"Verified" below means checked by a test or by a measurement on 2026-12-05; "not verified"
means it is our understanding but nobody checked it.

---

## 1. Key numbers

| What | Value | Where in the code | Tag | Verified |
|---|---|---|---|---|
| Photo on the server after the laptop fetched it | **0 s**: dropped while the response is built ("read once") | `upload.py` `get_image` | [CLAUDE → TEAM] | Test `test_photo_is_dropped_once_fetched`; tunnel test: second request → 410 |
| Upload → laptop has it → deleted on server (over the tunnel) | 0.7 s and 0.9 s (two pages, measured) | — | — | Measured, see section 8 |
| Session lifetime | 15 min, **counted from when the QR code is created**, not from the upload | `upload.py` `TTL_SECONDS` | [EXISTING] | Expiry removing a session: test `test_expiry_drops_session`; the 15-min value itself: code only |
| Expired sessions removed on a timer | every 30 s, also when no request comes in | `upload.py` `SWEEP_SECONDS`, `_sweep_forever` | 30 s value: [CLAUDE]; timer itself: [CLAUDE → TEAM] | Test `test_sweep_expires_sessions_without_any_request` |
| Worst case for a photo that is never fetched | about **15 min 30 s** after the QR code was created (15 min + one sweep interval), while the server runs | — | — | Follows from the two values above |
| Server stops | all sessions and photos dropped | `upload.py` `lifespan` | [CLAUDE] | Test `test_shutdown_drops_all_sessions` |
| Photos per session | max 12 | `MAX_IMAGES` | [EXISTING] | Test `test_wrong_token_and_type_and_limits` |
| Size per photo | max 10 MB | `MAX_BYTES` | [EXISTING] | Code only |
| Accepted types | JPEG, PNG, HEIC, HEIF | `ALLOWED_TYPES` | [EXISTING] | Test (GIF is refused) |
| Link secret | 32 random bytes (256 bit, `secrets.token_urlsafe(32)`), compared in constant time; session id is a random UUID4 | `create_session`, `_session` | [EXISTING] | Test (wrong token → 403) |
| Live updates blocked → switch to polling | after 4 s without the server's `hello` event | `app.js` `listenUpload` | [CLAUDE] | Tunnel test: page switched to polling |
| Polling interval | 1.5 s | `app.js` `pollUpload` | [EXISTING] | Tunnel test |
| Phone photo before sending | scaled to ≤ 2400 px long edge, re-encoded as JPEG 0.85 (this drops EXIF/GPS) | `m.js` `prepare` | [EXISTING] | Code only. **Exception:** if the browser cannot decode the photo (older iOS), the original is sent **with** its EXIF data |
| Photo before it goes to Claude | scaled to ≤ 2000 px, JPEG 0.85 | `app.js` `downscale` | [EXISTING] | Code only |
| Server log | method, path, status, duration. The path contains the session id, **never the token**, never a body | `api.py` `access_log` | [EXISTING] | Read in the server output on 2026-12-05 |
| Browser caching | `Cache-Control: no-store` on every response | `api.py` `access_log` | [EXISTING] | Seen in the tunnel response headers |
| Backend tests | 54 pass, 1 fails: `test_bundle_is_current`, which **already failed on `main` before these changes** (the rules bundle needs `python -m navigator.knowledge.compile`) | `backend/tests` | — | Run on 2026-12-05 |

---

## 2. Where a booklet photo exists, and for how long

| # | Place | How long | Deleted by | Tag | Verified |
|---|---|---|---|---|---|
| 1 | **Phone** (page memory) | Until the phone presses "done" (then the previews are released) or the page is closed | `m.js` `finish` | [EXISTING] | Code only |
| 1b | Phone gallery | Photos taken through the page open the camera directly (`capture="environment"`) and are **usually** not saved to the gallery; a photo **picked from** the gallery stays there, of course | — | [EXISTING] | Not verified per phone model |
| 2 | **Cloudflare** (tunnel only) | Only in transit. Cloudflare decrypts the HTTPS traffic at its edge and passes it to the Mac | — | [TEAM] chose the tunnel | We store nothing there; Cloudflare's internal handling is under its terms, **not verified by us** |
| 3 | **Server memory** (the Mac running uvicorn) | Until the laptop fetched it (read once); unfetched: until "done"/continue/new visit/tab close, at most ~15 min 30 s | `upload.py` | [CLAUDE → TEAM] | Tests + tunnel measurement |
| 4 | **Pharmacist's browser** (laptop) | Until "New visit" or the tab is closed: it is needed there to read the booklet | `app.js` `newVisit` | [EXISTING] | Code only |
| 5 | **Anthropic** (Claude reads the booklet) | See section 6: **this is the place we do not control** | — | [EXISTING] reader; open question for the team | Not verified |
| — | Disk, database, log files | Never: the server keeps photos in memory only and logs no bodies | — | [EXISTING] | Code review |

What the laptop does with the server session:

- Phone presses **"done"** → the laptop waits for any photo still downloading, then deletes the
  whole session (`finishUpload` → `DELETE`). [EXISTING]
- Pharmacist **continues** to the next step → same (`submitVisit` → `finishUpload`). [EXISTING]
- **"New visit"** or **closing/leaving the tab** → session deleted (`closeUpload(true)`; on
  closing it is sent with `keepalive`, which can fail if the laptop is offline or crashes; that
  case is what the 30 s sweep is for). [EXISTING], sweep [CLAUDE → TEAM]
- Session **expired** → the page makes a new QR code if nothing was received yet. [EXISTING]

Limits of "deleted":

- Python frees the memory of a deleted photo for reuse but does not overwrite it immediately.
  Only stopping the server process guarantees the memory is released. **Stop the server and
  the tunnel after a demo.** [CLAUDE] recommendation
- macOS encrypts swap space by default, so if memory is ever swapped to disk it is not readable
  as plain data. Not verified on the demo Mac.

---

## 3. Cloudflare Tunnel

### Decision

- Requirement: **free, nothing to pay.** [TEAM]
- **Tunnel instead of Pages or Workers.** [CLAUDE → TEAM] (Claude recommended it, the team said
  "let's connect" and it was set up.) Reasons:
  - Cloudflare **Pages** only serves static files; our backend is Python. Not possible.
  - Cloudflare **Workers (free)** would need a rewrite of the backend to JavaScript plus
    Cloudflare storage for the upload sessions, which puts photos on Cloudflare.
  - **Cloudflare Containers** (prepared in `wrangler.jsonc`, `Dockerfile`, `deploy/cloudflare/`)
    needs the paid Workers plan (about $5/month), per our README. Not used, not deleted.
  - **Tunnel**: free, runs the unchanged app, and photos only exist in the memory of the
    computer that runs the server.
- **Quick tunnel** (no Cloudflare account, random `https://<words>.trycloudflare.com` address)
  instead of a named tunnel. [CLAUDE] A fixed address would need a domain on Cloudflare (costs money).

### Who can reach it

- **Anyone who has the address**, on any device and network (laptops, phones, mobile data).
  It is not limited to the Mac that runs it.
- It only works while that computer is awake and runs both the server and `cloudflared`.
- Every restart of `cloudflared` gives a **new address**. The QR code always uses the address the
  laptop opened the app with, so open the tunnel address on the laptop too, not `localhost`.
- Everyone using the address shares the same server (same memory, same API key).
- Cloudflare's own message for quick tunnels: no uptime guarantee, meant for testing.

### Run it (macOS)

```bash
brew install cloudflared
```

Terminal 1, from the repository root (set the API key first if photos should be read, section 5):

```bash
.venv/bin/python -m uvicorn navigator.api:app --app-dir backend --port 8000 --workers 1 --proxy-headers --forwarded-allow-ips="*" --no-access-log
```

Terminal 2:

```bash
cloudflared tunnel --url http://localhost:8000
```

Open the printed `https://….trycloudflare.com` address on the laptop. Windows commands: see README.

- `--workers 1` is required: upload sessions live in the memory of **one** process. [EXISTING]
- `--proxy-headers --forwarded-allow-ips="*"` lets the app see that the visitor used `https`, so
  the QR code contains the `https` tunnel address. [EXISTING]
- Observed on 2026-12-05: the new address was not found on the Mac for about a minute after the
  tunnel started (the Mac's DNS had cached "not found" from an early lookup). It resolved by
  itself. If someone gets "site not found" right after a restart: wait a minute, reload.

### Fix: photos did not arrive on the laptop through the tunnel

- **Symptom (reported 2026-12-05):** photo uploaded on the phone, nothing on the laptop. The
  server log showed the upload and "done", but the laptop never fetched the photo.
- **Cause (verified):** the laptop learns about new photos through Server-Sent Events, a
  connection that stays open. Through the quick tunnel the headers arrived, but Cloudflare held
  back every event: none arrived within 12 s, while locally the same event arrived immediately.
  Because the connection did not fail, the existing fallback to polling never started.
- **Tried and reverted** [CLAUDE]: sending the content type as exactly `text/event-stream`
  (without `; charset=utf-8`). Events were still held back, so this was not the cause.
- **Fix** [CLAUDE]: the server sends a `hello` event as the first message on the stream
  (`upload.py` `session_events`). If the laptop has not received it after 4 s, it closes the
  stream and polls every 1.5 s (`app.js` `listenUpload`). Without the tunnel nothing changes.
  - Why 4 s [CLAUDE]: long enough for a slow first connection, short enough that the
    pharmacist does not notice; with polling, a photo appears within about 1.5 s.
  - Not verified: whether a **named** tunnel or the paid Containers setup also hold events back.
    The fallback covers both cases anyway.

---

## 4. G1 and G2: how long photos stay on the server

Both were proposed by Claude after a review of the upload code and approved by the team:
**[CLAUDE → TEAM]**.

### G1: expiry on a timer

- **Before:** expired sessions were only removed as a side effect of a request to the upload
  part of the server (`_cleanup` ran inside requests). If the laptop crashed, lost its network
  or the browser was killed, the "delete" message never arrived, and with nobody using the app
  the photos stayed in memory **until the next request or until the server stopped**, possibly hours.
- **Now:** a background task (`_sweep_forever`, started by the app's `lifespan`) runs the
  clean-up every 30 s, whether or not requests come in.
- **Also** [CLAUDE]: on server shutdown all sessions are cleared explicitly.
- Interval of 30 s [CLAUDE]: the check costs nothing; 30 s bounds the overshoot past 15 min.

### G2: read once

- **Before:** every photo stayed on the server until the whole session ended (done / continue /
  new visit / tab closed / 15 min), although the laptop had its copy within about 1.5 s. Example:
  page 1 sent at 10:00:00, pages 2–6 photographed until 10:04:00 → page 1 sat on the server
  for 4 minutes without need.
- **Now:** when the laptop fetches photo *n*, the server replaces it with an empty marker
  **before** sending the response. A second request for photo *n* gets `410 Gone`. The count and
  numbering of photos stay the same, so the polling logic is unaffected.
- **Trade-off** [CLAUDE → TEAM]: if the download to the laptop breaks halfway (network hiccup),
  the photo is already gone from the server and that page must be photographed again. The team
  approved this simple variant. **Not chosen:** deleting only after the laptop confirms receipt
  (safer against lost photos, more code). Revisit if lost photos happen in practice.
- **Laptop side** [CLAUDE]: on `410` for a photo the page stops retrying (a retry cannot help)
  and does not count it in "Photos received from the phone: n". **There is no visible warning
  yet**: adding a new UI text means editing the message catalogs (DE/FR/EN/IT) and rebuilding the
  knowledge bundle, which also contains the rules, so this was left out on purpose. Open item.

---

## 5. API key for reading booklet photos (for whoever builds on this)

- The Cloudflare **Containers** instructions say to store the key as a Worker secret. **With the
  tunnel that does not apply.** The key belongs to the computer that runs the server, as an
  environment variable, set before uvicorn starts:

  ```bash
  export ANTHROPIC_API_KEY="sk-ant-..."
  ```

- The app does **not** load `.env` files by itself (`.env` is in `.gitignore`, but nothing reads it). [EXISTING]
- The key is used only by the Python server (`booklet/reader.py`); nothing in `frontend/`
  touches it. Keep it that way. [EXISTING]
- Known bug [EXISTING], not fixed: `reader_configured()` only checks the environment variables
  `ANTHROPIC_API_KEY`, `ANTHROPIC_AUTH_TOKEN`, `ANTHROPIC_PROFILE`. After a plain
  `ant auth login` (which the README mentions) the page says the reader is unavailable although
  the SDK would find the credentials. Setting `ANTHROPIC_API_KEY` avoids it.
- **The tunnel address is public and the app has no login: anyone with the address can send
  photos to be read and use up the credits.** Recommendations [CLAUDE]: a separate key only for the
  hackathon, a spending limit in the Anthropic Console, delete the key afterwards, do not post the
  tunnel address publicly. Share a key privately, never in git, the group chat or a screenshot.

---

## 6. Privacy: what holds, what does not

Requirement [TEAM]: *a booklet photo must never be usable in another context, and must be
completely deleted after the consultation from every server and every place it may be stuck.*

What the prototype guarantees (with the server running as documented):

- Photos never touch a disk, a database or a log on our server. [EXISTING]
- Each phone photo is on our server only until the laptop fetched it (G2), and never longer than
  about 15 min 30 s after the QR code was created (G1 + TTL). Verified by tests.
- Each link works for one session only, with a 256-bit secret, and expires.

**Where the requirement is NOT met yet:**

1. **Claude (Anthropic) reading the photo.** Every photo that is read is sent to the Claude API
   (`claude-fable-5-2` on branch `reader-fable`, `claude-opus-5-5` on `main`; `booklet/reader.py`). Our understanding, **not verified against the
   current Anthropic terms in this session**: Anthropic does not train models on API data by
   default, but keeps API inputs and outputs for a limited period (up to about 30 days) unless the
   organisation has a **Zero Data Retention (ZDR)** agreement with Anthropic. ZDR is an agreement,
   not a setting in the code. Claude Opus 5.5 is eligible for it; Claude Fable 5.2 needs 30-day retention
   and is not available under ZDR unless Anthropic expressly authorises it. The reader also uses
   Anthropic's refusal fallback (`fallbacks="default"`), which can re-run the request on another
   Claude model, still within Anthropic.
   → Until this is settled: **demo only with the fictional booklets** from the data pack. [CLAUDE] recommendation
2. **Cloudflare** decrypts the traffic at its edge (section 2, #2). It is a processor in the chain.
3. **Older iOS fallback** sends the original photo including EXIF/GPS (section 1).
4. **No warning** when a photo is lost on the way (G2 trade-off, section 4).

---

## 7. The real version (not decided, for the pitch and the refinement)

All of this is a **[CLAUDE] suggestion**; nothing here is decided.

The privacy rules are in the app, not in the tunnel: memory only, read once, 15-minute limit,
timed sweep, single-use links, HTTPS. They apply wherever the server runs. What changes in a real
version is who runs the server and under which contracts:

1. **On-premise per pharmacy:** the app runs on the pharmacy's own computer (like the Mac now).
   The phone reaches it through the pharmacy Wi-Fi or a permanent (named) Cloudflare Tunnel on the
   pharmacy's domain. Photos never leave the pharmacy except for the reading step. With a tunnel,
   Cloudflare is a processor and needs a data processing agreement.
2. **Central hosted service:** one server in a Swiss or EU data centre, same memory-only rules,
   no storage attached, data processing agreement with the host.

For both: health data is sensitive personal data under the Swiss Federal Act on Data
Protection (nDSG/revFADP), and pharmacists are bound by professional secrecy. The reading step
needs a ZDR agreement plus a data processing agreement with Anthropic, or Claude through a cloud
provider region in Switzerland/the EU, patient consent before the photo is taken, and manual
entry as the fallback.

Pitch sentence: *"Booklet photos are processed, never stored: they live only in memory, are
deleted the moment the pharmacist's screen has them, never touch a disk or a log, and are read
by an AI provider under a zero-retention agreement."* (The last part becomes true only with ZDR.)

---

## 8. Test evidence (2026-12-05)

Automated (`backend/tests/test_upload.py`):

| Test | Proves |
|---|---|
| `test_phone_flow_and_delete` | Full phone flow; after the laptop's delete the photos are gone (410) and the session is removed from memory |
| `test_photo_is_dropped_once_fetched` | G2: after one fetch the bytes are gone from server memory, a second fetch gets 410, the unfetched photo stays until fetched, numbering stays stable |
| `test_sweep_expires_sessions_without_any_request` | G1: an expired session with a photo is removed by the timer while no request is made. Checked that this test **fails** when the timer is effectively off |
| `test_shutdown_drops_all_sessions` | Stopping the app clears every session |
| `test_expiry_drops_session`, `test_wrong_token_and_type_and_limits`, `test_create_returns_qr_and_url`, `test_phone_page_served` | [EXISTING] tests, still pass |

Manual, through the quick tunnel (laptop page in a browser on the tunnel address, the phone
simulated with `curl` using a fictional data-pack page `B1_Meier_p1-2.jpg` / `p3-4.jpg`):

| Time (server log) | Event |
|---|---|
| 11:19:46.01 | Page 1 uploaded |
| 11:19:46.75 | Laptop fetched page 1 → dropped on the server |
| 11:19:50.20 | Second request for page 1 → 410 |
| 11:19:50.36 | Page 2 uploaded |
| 11:19:51.25 | Laptop fetched page 2 → dropped |
| 11:19:54 | "done"; laptop shows "Photos received from the phone: 2"; session deleted (410) |

Not tested: a real phone camera on iOS and Android after these changes (the first real-phone
test before the fix reached the server, see section 3); the Windows commands.

---

## 9. Decision log

| # | Decision | Tag | Alternatives / note |
|---|---|---|---|
| D1 | Hosting must be free | [TEAM] | — |
| D2 | Photos must never be reusable elsewhere and must be fully deleted after the consultation | [TEAM] | Requirement; see section 6 for where it is not met yet |
| D3 | Cloudflare Tunnel instead of Pages / Workers / Containers | [CLAUDE → TEAM] | Pages cannot run Python; Workers need a rewrite; Containers cost money |
| D4 | Quick tunnel (no account, changing address) | [CLAUDE] | Named tunnel needs a domain |
| D5 | SSE `hello` event + 4 s fallback to polling | [CLAUDE] | Bug fix; content-type change tried and reverted |
| D6 | G1: expiry on a 30 s timer | [CLAUDE → TEAM] (30 s value [CLAUDE]) | — |
| D7 | Clear all sessions on shutdown | [CLAUDE] | — |
| D8 | G2: read once, delete before sending | [CLAUDE → TEAM] | Delete after the laptop confirms receipt (not chosen) |
| D9 | Lost photo: no retry, not counted, no warning text | [CLAUDE] | Warning needs catalog + bundle rebuild; open item |
| D10 | Knowledge bundle not rebuilt (pre-existing failing test left as is) | [CLAUDE] | Rebuilding changes the rules data; the team's call |
| D11 | `reader_configured` bug documented, not fixed | [CLAUDE] | Out of scope for the tunnel change |
| D12 | Demo with fictional booklets only until the Anthropic retention question is settled | [CLAUDE] recommendation | Open for the team |
| D13 | Changes pushed on branch `tunnel-qr-upload`, not on `main` | [CLAUDE] | Team merges after review |
| D14 | Local Mac entry in `.claude/launch.json` not committed | [CLAUDE] | Machine-specific |

## 10. Open items for the refinement

1. Settle the Anthropic retention question (ZDR agreement, or another way to read the booklet). — D12
2. Show a warning when a phone photo is lost (needs DE/FR/EN/IT texts + bundle rebuild). — D9
3. Rebuild the knowledge bundle so `test_bundle_is_current` passes. — D10
4. Fix `reader_configured` for `ant auth login`. — D11
5. Decide whether the older-iOS fallback may send EXIF data, or should refuse instead.
6. Test with real phones (iOS and Android) through the tunnel.
7. For anything beyond a demo: access protection for the public address (login or Cloudflare Access).
