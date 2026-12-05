---
name: dont-swap-tunnel-mid-test
description: "Mistake: Claude stopped its quick tunnel and reloaded the demo page while Marek was mid-test; the explainer click then went nowhere. Run one tunnel, never swap it during a test."
metadata:
  type: feedback
---

On 2026-12-05, during Marek's hotspot test, Claude had started a Cloudflare quick tunnel and Marek started a second one himself. Claude stopped its own tunnel and navigated the browser pane to Marek's address without asking. Marek was still working on the old address (booklet read, questions answered), so his "Open patient explainer" click never reached the server and looked like a bug. The explainer itself was fine.

**Why:** a quick-tunnel address dies with its `cloudflared` process, and reloading the page drops the visit (nothing is stored). Any page or phone on the old address breaks silently.

**How to apply:** run exactly one tunnel, started by whoever runs the demo. Before stopping a tunnel, restarting the server or reloading the demo page, ask whether someone is using it. When something "doesn't work" during a test, check the server log first: a missing request means the click never arrived, not a bug in that endpoint.
