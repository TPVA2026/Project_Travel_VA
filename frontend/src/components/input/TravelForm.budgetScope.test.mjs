import test from "node:test";
import assert from "node:assert/strict";
import { JSDOM, VirtualConsole } from "jsdom";
import { build } from "esbuild";
import { mkdtemp, rm } from "node:fs/promises";
import { join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import React, { act } from "react";
import { localTodayIso, addDaysIso, MAX_TRIP_DAYS, computeFallbackBudgetSuggestion } from "./travelRequest.js";

const today = localTodayIso();
const startSoon = today;
const endSoon = addDaysIso(today, MAX_TRIP_DAYS - 1);

// Per person is a switch. It stays off and hidden until the party has two or more travelers.
test("M1 budget scope: groups default to a total budget; solo stays per person", async () => {
  const runtimeErrors = [];
  const virtualConsole = new VirtualConsole();
  virtualConsole.on("jsdomError", error => runtimeErrors.push(error.message));
  const dom = new JSDOM('<div id="root"></div>', { url: "http://localhost/", virtualConsole });
  const doc = dom.window.document;
  let fetchCalls = [];
  let validateImpl = async () => ({ ok: true, json: async () => ({ valid: true }) });
  const replacements = {
    window: dom.window, document: doc, navigator: dom.window.navigator,
    HTMLElement: dom.window.HTMLElement, FormData: dom.window.FormData,
    sessionStorage: dom.window.sessionStorage, localStorage: dom.window.localStorage,
    requestAnimationFrame: callback => setTimeout(callback, 0),
    IS_REACT_ACT_ENVIRONMENT: true,
    fetch: async (url, options) => {
      fetchCalls.push({ url, payload: options?.body ? JSON.parse(options.body) : undefined });
      if (url === "/api/v1/requests/validate") return validateImpl(options);
      if (String(url).startsWith("/api/v1/requests/budget-suggestion")) {
        const parsed = new URL(url, "http://localhost");
        return {
          ok: true,
          json: async () => computeFallbackBudgetSuggestion({
            destination: parsed.searchParams.get("destination") || "",
            departure: parsed.searchParams.get("departure") || "",
            durationDays: Number(parsed.searchParams.get("durationDays")) || 2,
            travelers: Number(parsed.searchParams.get("travelers")) || 2,
          }),
        };
      }
      throw new Error(`Unexpected fetch ${url}`);
    },
  };
  const originals = new Map(Object.keys(replacements).map(key => [key, Object.getOwnPropertyDescriptor(globalThis, key)]));
  for (const [key, value] of Object.entries(replacements)) Object.defineProperty(globalThis, key, { configurable: true, writable: true, value });
  const temp = await mkdtemp(fileURLToPath(new URL("../../../node_modules/.request-form-test-", import.meta.url)));
  const output = join(temp, "BudgetScopeHarness.mjs");
  await build({
    stdin: { contents: 'export { default } from "./TravelForm.jsx";\n', resolveDir: fileURLToPath(new URL(".", import.meta.url)), loader: "js" },
    outfile: output, bundle: true, format: "esm", platform: "node", jsx: "automatic", packages: "external",
    loader: { ".png": "dataurl", ".jpg": "dataurl", ".svg": "dataurl" }, define: { "import.meta.env.VITE_API_BASE": "undefined" },
  });
  let root;
  const tick = () => new Promise(resolve => setTimeout(resolve, 10));
  const actOn = async callback => { await act(async () => { callback(); await tick(); }); };
  const field = name => doc.getElementById(name) ?? doc.querySelector(`[name="${name}"]`);
  const fill = async (name, value) => actOn(() => { const control = field(name); assert.ok(control, name); Object.getOwnPropertyDescriptor(Object.getPrototypeOf(control), "value").set.call(control, value); control.dispatchEvent(new dom.window.Event("input", { bubbles: true })); });
  const button = label => [...doc.querySelectorAll("button")].find(node => node.getAttribute("aria-label") === label || node.textContent.replace("‹", "").trim() === label);
  const click = async label => actOn(() => { assert.ok(button(label), label); button(label).click(); });
  const visible = () => [...doc.querySelectorAll(".request-step")].filter(node => !node.hidden).map(node => Number(node.dataset.step));
  const validateCalls = () => fetchCalls.filter(call => call.url === "/api/v1/requests/validate");
  const toParty = async () => {
    await fill("departureLocation", "Ha Noi");
    await click("Next");
    await fill("startDate", startSoon);
    await fill("endDate", endSoon);
    await click("Next");
    assert.deepEqual(visible(), [2]);
  };
  try {
    const { default: TravelForm } = await import(pathToFileURL(output).href);
    const { createRoot } = await import("react-dom/client");
    const { MemoryRouter, Routes, Route } = await import("react-router-dom");
    const mount = async () => {
      if (root) await act(async () => root.unmount());
      sessionStorage.clear();
      root = createRoot(doc.querySelector("#root"));
      await actOn(() => root.render(React.createElement(MemoryRouter, null, React.createElement(Routes, null,
        React.createElement(Route, { path: "/", element: React.createElement(TravelForm) }),
        React.createElement(Route, { path: "/results", element: React.createElement("p", { id: "results-probe" }, "results") }),
      ))));
    };

    await mount();
    await toParty();
    const segmented = () => doc.querySelector(".request-scope-segmented");
    assert.equal(doc.querySelector("#request-step-2 [role='radiogroup']"), null, "No preset traveler choice buttons");
    assert.equal(segmented(), null, "Budget scope segmented toggle is removed");
    await fill("travelerCount", "1");
    assert.equal(segmented(), null);
    assert.equal(field("budgetScope").value, "perPerson");
    await fill("budgetAmount", "3000000");
    assert.equal(doc.querySelector(".budget-per-person-hint")?.textContent, "Solo traveler · per-person budget");
    await click("Next");
    await click("Back");
    await fill("travelerCount", "4");
    assert.equal(field("travelerCount").type, "number");
    assert.equal(field("travelerCount").value, "4");
    assert.equal(segmented(), null, "No segmented toggle shown for groups either");
    assert.equal(field("budgetScope").value, "group", "A group silently uses group scope");
    assert.equal(doc.querySelector(".budget-per-person-hint")?.textContent, "~750,000 VND / traveler");
    assert.equal(doc.getElementById("budgetAmount-error")?.textContent, "Enter at least 12,000,000 VND.");
    await fill("budgetAmount", "12000000");
    assert.equal(doc.querySelector(".budget-per-person-hint")?.textContent, "~3,000,000 VND / traveler");
    await click("Next");
    await click("Next");
    assert.deepEqual(visible(), [4]);
    assert.equal(doc.querySelector(".request-review > div:nth-child(5) dd").textContent, "12,000,000 VND");
    assert.doesNotMatch(doc.querySelector(".request-review > div:nth-child(5) dd").textContent, /for the group|per person/);
    await click("Create itinerary");
    assert.equal(validateCalls().at(-1).payload.travelers.count, 4);
    assert.equal(validateCalls().at(-1).payload.budget.scope, "group");

    await mount();
    await toParty();
    await fill("travelerCount", "2");
    await fill("budgetAmount", "6500000");
    assert.equal(field("budgetScope").value, "group");
    assert.equal(doc.querySelector(".budget-per-person-hint")?.textContent, "~3,250,000 VND / traveler");
    await click("Next");
    await click("Next");
    assert.deepEqual(visible(), [4]);
    assert.equal(doc.querySelector(".request-review > div:nth-child(5) dd").textContent, "6,000,000 VND");
    await click("Create itinerary");
    assert.equal(validateCalls().at(-1).payload.budget.amount, 6000000);
    assert.equal(validateCalls().at(-1).payload.budget.scope, "group");

    await mount();
    await toParty();
    await fill("travelerCount", "1");
    await fill("budgetAmount", "3000000");
    await click("Next");
    await click("Next");
    assert.equal(doc.querySelector(".request-review > div:nth-child(5) dd").textContent, "3,000,000 VND");
    await click("Create itinerary");
    assert.equal(validateCalls().at(-1).payload.travelers.count, 1);
    assert.equal(validateCalls().at(-1).payload.budget.amount, 3000000);
    assert.equal(validateCalls().at(-1).payload.budget.scope, "perPerson");
    assert.deepEqual(runtimeErrors, []);
  } finally {
    if (root) await act(async () => root.unmount());
    await rm(temp, { recursive: true, force: true });
    dom.window.close();
    for (const [key, descriptor] of originals) { if (descriptor) Object.defineProperty(globalThis, key, descriptor); else delete globalThis[key]; }
  }
});
