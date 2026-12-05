---
name: quick-tunnel-dies-on-network-change
description: "Mistake: a trycloudflare quick tunnel does not survive a network switch (hotspot → Wi-Fi); Cloudflare deletes it and cloudflared loops on 'Tunnel not found'. Restart cloudflared, new address."
metadata:
  type: feedback
---

On 2026-12-05 Claude told Marek that `cloudflared` reconnects after a network drop and keeps the same quick-tunnel address. When Marek switched the laptop from his phone hotspot to Wi-Fi, the uvicorn server kept running, but the tunnel kept failing with `Register tunnel error ... "Unauthorized: Tunnel not found"`: Cloudflare had deleted the quick tunnel. Only a restart of `cloudflared` (new `*.trycloudflare.com` address) fixed it.

Also seen: a brand-new quick-tunnel address can fail with "Could not resolve host" for about 30 s on the laptop, because the local DNS has not picked it up yet. The tunnel already works; wait and reload.

**Why:** quick tunnels are account-less and temporary; after a disconnect Cloudflare may drop them for good.

**How to apply:** after any network change, sleep or long drop, check the `cloudflared` output. On "Tunnel not found", stop it and start a new one, open the new address on the laptop and rescan the QR code. For a demo, start the tunnel on the network you will present on, and do not switch networks afterwards. A named tunnel (README) keeps a fixed address. See [[dont-swap-tunnel-mid-test]].
