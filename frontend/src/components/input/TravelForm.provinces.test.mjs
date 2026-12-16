import test from "node:test";
import assert from "node:assert/strict";
import { JSDOM, VirtualConsole } from "jsdom";
import { build } from "esbuild";
import { mkdtemp, rm } from "node:fs/promises";
import { join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import React, { act } from "react";
import { localTodayIso, addDaysIso, MAX_TRIP_DAYS, computeFallbackBudgetSuggestion } from "./travelRequest.js";
import { allProvincesSorted, POPULAR_PROVINCES } from "./provinces.js";

const today = localTodayIso();
const startSoon = today;
const endSoon = addDaysIso(today, MAX_TRIP_DAYS - 1);

// DOM-level integration: departure and destination open a city picker on click
// (not autofocus), suggest the 11 supported provinces as you type, and never require a list value.
test("M1 city picker: opens on click, typing or ArrowDown, not on autofocus; free text sent as typed", async () => {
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
  const output = join(temp, "ProvinceHarness.mjs");
  await build({
    stdin: { contents: 'export { default } from "./TravelForm.jsx";\n', resolveDir: fileURLToPath(new URL(".", import.meta.url)), loader: "js" },
    outfile: output, bundle: true, format: "esm", platform: "node", jsx: "automatic", packages: "external",
    loader: { ".png": "dataurl", ".jpg": "dataurl", ".svg": "dataurl" }, define: { "import.meta.env.VITE_API_BASE": "undefined" },
  });
  let root;
  const tick = () => new Promise(resolve => setTimeout(resolve, 20));
  const actOn = async callback => { await act(async () => { callback(); await tick(); }); };
  const field = name => doc.getElementById(name) ?? doc.querySelector(`[name="${name}"]`);
  const fill = async (name, value) => actOn(() => { const control = field(name); assert.ok(control, name); Object.getOwnPropertyDescriptor(Object.getPrototypeOf(control), "value").set.call(control, value); control.dispatchEvent(new dom.window.Event("input", { bubbles: true })); });
  const clickField = async name => actOn(() => { const control = field(name); assert.ok(control, name); control.dispatchEvent(new dom.window.Event("pointerdown", { bubbles: true })); control.click(); });
  const button = label => [...doc.querySelectorAll("button")].find(node => node.getAttribute("aria-label") === label || node.textContent.replace("‹", "").trim() === label);
  const click = async label => actOn(() => { assert.ok(button(label), label); button(label).click(); });
  const radio = async (name, value) => actOn(() => doc.querySelector(`[name="${name}"][value="${value}"]`).click());
  const visible = () => [...doc.querySelectorAll(".request-step")].filter(node => !node.hidden).map(node => Number(node.dataset.step));
  const validateCalls = () => fetchCalls.filter(call => call.url === "/api/v1/requests/validate");
  const key = async (name, k) => actOn(() => field(name).dispatchEvent(new dom.window.KeyboardEvent("keydown", { key: k, bubbles: true, cancelable: true })));
  const optionNames = name => [...doc.querySelectorAll(`#${name}-suggestions [role="option"] .request-city-name`)].map(node => node.textContent);
  const sectionNames = (name, section) => [...doc.querySelectorAll(`#${name}-suggestions [data-section="${section}"] [role="option"] .request-city-name`)].map(node => node.textContent);
  const heading = (name, section) => doc.querySelector(`#${name}-suggestions [data-section="${section}"] .request-city-heading`)?.textContent;
  const listShown = name => !doc.getElementById(`${name}-suggestions`).hidden;
  const noWards = labels => assert.equal(labels.some(label => /phường|xã|đặc khu/i.test(label)), false, "No ward suggestions");
  try {
    const { default: TravelForm } = await import(pathToFileURL(output).href);
    const { createRoot } = await import("react-dom/client");
    const { MemoryRouter, Routes, Route } = await import("react-router-dom");
    const mount = async () => {
      if (root) await act(async () => root.unmount());
      sessionStorage.clear();
      fetchCalls = [];
      root = createRoot(doc.querySelector("#root"));
      await actOn(() => root.render(React.createElement(MemoryRouter, null, React.createElement(Routes, null,
        React.createElement(Route, { path: "/", element: React.createElement(TravelForm) }),
        React.createElement(Route, { path: "/results", element: React.createElement("p", { id: "results-probe" }, "results") }),
      ))));
    };

    await mount();
    const departure = field("departureLocation");
    assert.equal(departure.getAttribute("role"), "combobox");
    assert.equal(departure.getAttribute("aria-autocomplete"), "list");
    assert.equal(departure.getAttribute("aria-controls"), "departureLocation-suggestions");
    assert.equal(departure.getAttribute("autocomplete"), "off");
    assert.equal(departure.getAttribute("aria-expanded"), "false");
    assert.equal(listShown("departureLocation"), false);

    // Step render and programmatic/autofocus must not open the panel.
    await actOn(() => departure.focus());
    assert.equal(doc.activeElement, departure, "Input can still receive autofocus");
    assert.equal(listShown("departureLocation"), false, "Autofocus does not open the panel");
    assert.equal(departure.getAttribute("aria-expanded"), "false");
    assert.equal(doc.querySelector('[aria-label="Clear departing from"]'), null, "Clear button hidden when empty");

    // Clear button appears when non-empty and clears the field cleanly, and panel never flips above.
    await fill("departureLocation", "Huế");
    assert.equal(doc.getElementById("departureLocation-suggestions").classList.contains("request-city-panel--above"), false);
    const clearDep = doc.querySelector('[aria-label="Clear departing from"]');
    assert.ok(clearDep, "Clear button shown when non-empty");
    assert.equal(clearDep.className, "request-combobox-clear");
    await actOn(() => clearDep.click());
    assert.equal(departure.value, "");
    assert.equal(doc.querySelector('[aria-label="Clear departing from"]'), null);

    // A user click opens the browse panel: popular (5) then all 11 supported provinces, A–Z.
    await clickField("departureLocation");
    assert.equal(departure.getAttribute("aria-expanded"), "true");
    assert.equal(listShown("departureLocation"), true);
    assert.equal(heading("departureLocation", "popular"), "Popular cities");
    assert.deepEqual(sectionNames("departureLocation", "popular"), [...POPULAR_PROVINCES]);
    assert.equal(heading("departureLocation", "all"), "All provinces & cities");
    assert.deepEqual(sectionNames("departureLocation", "all"), allProvincesSorted());
    assert.equal(sectionNames("departureLocation", "all").length, 11);
    const lamDongHint = [...doc.querySelectorAll("#departureLocation-suggestions [data-section=\"popular\"] [role=\"option\"]")]
      .find(node => node.querySelector(".request-city-name")?.textContent === "Lâm Đồng")
      ?.querySelector(".request-city-hint")?.textContent;
    assert.equal(lamDongHint, "Da Lat · Vietnam");

    // Escape closes the panel without changing the text; clicking again reopens it.
    await key("departureLocation", "Escape");
    assert.equal(listShown("departureLocation"), false);
    assert.equal(departure.value, "");
    await clickField("departureLocation");
    assert.equal(listShown("departureLocation"), true);
    await key("departureLocation", "Escape");
    assert.equal(listShown("departureLocation"), false);

    // ArrowDown (and Alt+ArrowDown) opens the panel from a focused, closed field.
    await actOn(() => departure.focus());
    assert.equal(listShown("departureLocation"), false);
    await key("departureLocation", "ArrowDown");
    assert.equal(listShown("departureLocation"), true);
    await key("departureLocation", "Escape");
    assert.equal(listShown("departureLocation"), false);
    await actOn(() => {
      departure.focus();
      departure.dispatchEvent(new dom.window.KeyboardEvent("keydown", { key: "ArrowDown", altKey: true, bubbles: true, cancelable: true }));
    });
    assert.equal(listShown("departureLocation"), true);
    await key("departureLocation", "Escape");
    assert.equal(listShown("departureLocation"), false);

    // "h": provinces including Huế, no wards, nothing is filled in.
    await fill("departureLocation", "h");
    assert.equal(departure.getAttribute("aria-expanded"), "true");
    const hOptions = optionNames("departureLocation");
    assert.ok(hOptions.includes("Huế"));
    noWards(hOptions);
    assert.equal(doc.getElementById("departureLocation-suggestions-popular"), null, "No section headers while typing");
    assert.equal(departure.value, "h", "Never auto-filled");
    assert.equal(departure.hasAttribute("aria-activedescendant"), false, "Nothing preselected");
    await fill("departureLocation", "H");
    assert.deepEqual(optionNames("departureLocation"), ["Hà Nội", "Hồ Chí Minh", "Huế", "Khánh Hoà"]);

    // Keyboard: ArrowDown highlights, Enter picks the highlighted option and stays on the question.
    await key("departureLocation", "ArrowDown");
    await key("departureLocation", "ArrowDown");
    assert.equal(departure.getAttribute("aria-activedescendant"), "departureLocation-suggestions-1");
    assert.equal(doc.getElementById("departureLocation-suggestions-1").getAttribute("aria-selected"), "true");
    await key("departureLocation", "Enter");
    assert.equal(departure.value, "Hồ Chí Minh");
    assert.deepEqual(visible(), [0], "Picking does not submit the step");
    assert.equal(listShown("departureLocation"), false);

    // Escape closes a filtered list without changing the text.
    await fill("departureLocation", "da");
    assert.ok(optionNames("departureLocation").includes("Đà Nẵng"));
    noWards(optionNames("departureLocation"));
    await key("departureLocation", "Escape");
    assert.equal(listShown("departureLocation"), false);
    assert.equal(departure.value, "da");

    // Free text that matches nothing is kept as typed. Destination is on this same step.
    await fill("departureLocation", "Sa Pa town");
    assert.equal(listShown("departureLocation"), true, "The panel stays open to say there is no match");
    assert.equal(doc.querySelector("#departureLocation-suggestions .request-city-empty")?.textContent, "No matching cities — you can keep what you typed.");
    assert.equal(departure.value, "Sa Pa town");
    assert.deepEqual(visible(), [0]);

    // Focusing the destination does not open its panel; a click does.
    const destination = field("destination");
    assert.equal(destination.placeholder, "e.g. Huế");
    await actOn(() => destination.focus());
    assert.equal(listShown("destination"), false, "Focus does not open the destination panel");
    await clickField("destination");
    assert.equal(listShown("destination"), true);
    assert.equal(heading("destination", "popular"), "Popular destinations");
    assert.deepEqual(sectionNames("destination", "popular"), [...POPULAR_PROVINCES]);
    assert.equal(sectionNames("destination", "all").length, 11);

    await fill("destination", "hu");
    const huOptions = optionNames("destination");
    assert.deepEqual(huOptions, ["Huế"]);
    noWards(huOptions);
    await actOn(() => doc.getElementById("destination-suggestions-0").click());
    assert.equal(destination.value, "Huế");

    // "thu" may match Huế via the Thua Thien Hue alias, but never a ward.
    await fill("destination", "thu");
    assert.deepEqual(optionNames("destination"), ["Huế"]);
    noWards(optionNames("destination"));

    await fill("destination", "da lat");
    assert.deepEqual(optionNames("destination"), ["Lâm Đồng"]);
    await actOn(() => doc.getElementById("destination-suggestions-0").click());
    assert.equal(destination.value, "Lâm Đồng");

    // Accent-insensitive full names still keep suggestions open so users can click the accented name.
    for (const [typed, expected] of [
      ["Da Nang", "Đà Nẵng"],
      ["Ha Noi", "Hà Nội"],
      ["Hue", "Huế"],
    ]) {
      await fill("destination", typed);
      assert.equal(listShown("destination"), true, `${typed} keeps suggestions open`);
      assert.deepEqual(optionNames("destination"), [expected], `${typed} suggests ${expected}`);
    }

    await fill("destination", "Da Lat town");
    assert.equal(listShown("destination"), true, "No match still shows a keep-what-you-typed message");
    assert.equal(doc.querySelector("#destination-suggestions .request-city-empty")?.textContent, "No matching cities — you can keep what you typed.");
    assert.equal(doc.getElementById("destination-error"), null);
    await click("Next");
    assert.deepEqual(visible(), [1]);
    await fill("startDate", startSoon);
    await fill("endDate", endSoon);
    await click("Next");
    await fill("travelerCount", "2");
    await fill("budgetAmount", "9000000");
    await click("Next");
    await click("Next");
    await click("Create itinerary");
    const sent = validateCalls().at(-1).payload;
    assert.equal(sent.departureLocation, "Sa Pa town", "Free text is sent as typed");
    assert.equal(sent.preferences.destination, "Da Lat town", "A place outside the list is sent as typed");
    assert.equal(fetchCalls.some(call => call.url === "/api/v1/destinations"), false, "Static list, no destination API");

    // A selected province (including the Da Lat alias) is sent as the official name.
    await mount();
    await fill("departureLocation", "hanoi");
    assert.deepEqual(optionNames("departureLocation"), ["Hà Nội"]);
    await actOn(() => doc.getElementById("departureLocation-suggestions-0").click());
    await fill("destination", "da lat");
    assert.deepEqual(optionNames("destination"), ["Lâm Đồng"]);
    await actOn(() => doc.getElementById("destination-suggestions-0").click());
    await click("Next");
    await fill("startDate", startSoon);
    await fill("endDate", endSoon);
    await click("Next");
    await fill("travelerCount", "2");
    await fill("budgetAmount", "9000000");
    await click("Next");
    await click("Next");
    await click("Create itinerary");
    const selected = validateCalls().at(-1).payload;
    assert.equal(selected.departureLocation, "Hà Nội");
    assert.equal(selected.preferences.destination, "Lâm Đồng");
    assert.deepEqual(runtimeErrors, []);
  } finally {
    if (root) await act(async () => root.unmount());
    await rm(temp, { recursive: true, force: true });
    dom.window.close();
    for (const [key, descriptor] of originals) { if (descriptor) Object.defineProperty(globalThis, key, descriptor); else delete globalThis[key]; }
  }
});

test("M1 city picker CSS does not hover-tint the whole panel", async () => {
  const { readFile } = await import("node:fs/promises");
  const css = await readFile(new URL("../../index.css", import.meta.url), "utf8");
  assert.equal(css.includes(".request-city-panel:hover"), false, "No whole-panel hover fill");
  assert.equal(css.includes(".request-city-panel:focus-visible"), false, "Panel is not a focusable control");
  assert.match(css, /\.request-city-option:hover/);
  assert.match(css, /\.request-picker:hover/);
  assert.match(css, /\.request-picker:focus-visible/);
});

test("M1 answer history CSS shows the full answer without ellipsis", async () => {
  const { readFile } = await import("node:fs/promises");
  const css = await readFile(new URL("../../index.css", import.meta.url), "utf8");
  const question = css.match(/\.question-form \.request-thread-q\s*\{[^}]+\}/)?.[0] ?? "";
  const answer = css.match(/\.question-form \.request-thread-a\s*\{[^}]+\}/)?.[0] ?? "";
  assert.match(question, /request-thread-q/);
  assert.match(answer, /request-thread-a/);
  assert.doesNotMatch(question, /text-overflow:\s*ellipsis/);
  assert.doesNotMatch(answer, /text-overflow:\s*ellipsis/);
  assert.doesNotMatch(question, /white-space:\s*nowrap/);
  assert.doesNotMatch(answer, /white-space:\s*nowrap/);
  assert.equal(css.includes(".request-step-count"), false, "The n of 6 step counter styles are removed");
});
