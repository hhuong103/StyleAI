export default async function waitForApplication() {
  const origin = process.env.E2E_BASE_URL || "http://localhost:3000";
  const deadline = Date.now() + 60_000;
  while (Date.now() < deadline) {
    try {
      const web = await fetch(origin, { signal: AbortSignal.timeout(1000) });
      const api = await fetch(`${origin}/api/v1/auth/csrf`, {
        signal: AbortSignal.timeout(1000),
      });
      if (web.ok && api.ok) {
        const models = await fetch(`${origin}/api/v1/vell/models`, {
          signal: AbortSignal.timeout(5000),
        });
        if (!models.ok) throw new Error("VELL models endpoint is unavailable");
        const payload = await models.json();
        if (!Array.isArray(payload.data) || payload.data.length === 0) {
          throw new Error("VELL model fixtures are missing");
        }
        return;
      }
    } catch {
      /* The separately started web/API may still be starting. */
    }
    await new Promise((resolve) => setTimeout(resolve, 250));
  }
  throw new Error(
    `Web/API or VELL models not ready at ${origin}. Seed the catalog, run install_models() from app.modules.vell.bootstrap, and start the production web/API before E2E.`,
  );
}
