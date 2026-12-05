// Forwards every request to the single Navigator container (see wrangler.jsonc).
import { Container, getContainer } from "@cloudflare/containers";
import { env } from "cloudflare:workers";

export class Navigator extends Container {
  defaultPort = 8080;
  // Upload sessions expire after 15 minutes; keep the instance a little longer than that.
  sleepAfter = "20m";
  // The Worker secret is passed to the container as an environment variable.
  envVars = { ANTHROPIC_API_KEY: env.ANTHROPIC_API_KEY ?? "" };
}

export default {
  async fetch(request, env) {
    // Always the same instance name: one container, one memory.
    return getContainer(env.NAVIGATOR, "navigator").fetch(request);
  },
};
