import assert from "node:assert/strict";
import test from "node:test";

const origin = `http://127.0.0.1:${Number(process.env.GOVBRIDGE_TEST_PORT ?? 5173)}`;

test("the running frontend serves GovBridge and proxies backend health", async () => {
  const page = await fetch(origin);
  assert.equal(page.status, 200);
  assert.match(await page.text(), /<title>GovBridge/);

  const health = await fetch(origin + "/health");
  assert.equal(health.status, 200);
  assert.deepEqual(await health.json(), { status: "ok" });
});

test("journey proxy returns official checks without invented inventory", async () => {
  const response = await fetch(origin + "/api/journeys", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ origin: "Bengaluru", destination: "Ooty", date: "2099-01-01", travel: "both" }),
  });
  assert.equal(response.status, 200);
  const plan = await response.json();
  assert.equal(plan.steps.length, 4);
  assert.ok(plan.steps.every(step => step.mode === "ASSISTED" && step.url.startsWith("https://")));
  assert.equal(plan.availability, null);
});
