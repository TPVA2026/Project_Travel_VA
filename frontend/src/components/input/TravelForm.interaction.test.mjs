import test from "node:test";
import assert from "node:assert/strict";
import { JSDOM, VirtualConsole } from "jsdom";
import { build } from "esbuild";
import { mkdtemp, rm } from "node:fs/promises";
import { join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import React, { act } from "react";
import { ADDITIONAL_REQUIREMENTS_MAX, MAX_TRIP_DAYS, buildPayload, clientErrors, localTodayIso, localYearMonth, addDaysIso, addMonthsYm, addYearsIso, tripLimitHint, formatReturnLabel, computeFallbackBudgetSuggestion, defaultTripName, TRIP_NAME_MAX } from "./travelRequest.js";

const today = localTodayIso();
const currentMonth = localYearMonth();
const nextMonth = addMonthsYm(currentMonth, 1);
const lastThisMonth = addDaysIso(`${nextMonth}-01`, -1);
const startCross = lastThisMonth >= today ? lastThisMonth : addDaysIso(`${addMonthsYm(currentMonth, 2)}-01`, -1);
const endCross = addDaysIso(startCross, MAX_TRIP_DAYS - 1);
const startMax = addYearsIso(today, 1);
function showDate(iso) {
  return new Date(`${iso}T00:00:00Z`).toLocaleDateString("en-GB", { timeZone: "UTC", day: "numeric", month: "short", year: "numeric" });
}
function showMonth(value) {
  return new Date(`${value}-01T00:00:00Z`).toLocaleDateString("en-GB", { timeZone: "UTC", month: "long", year: "numeric" });
}
const monthWindowMax = addMonthsYm(currentMonth, 12);
const pickMonth = addMonthsYm(currentMonth, 4) <= monthWindowMax ? addMonthsYm(currentMonth, 4) : monthWindowMax;
const pickMonthPart = pickMonth.slice(5, 7);
const pickYearPart = pickMonth.slice(0, 4);

// DOM-level integration, not a browser visual or screen-reader test.
test("M1 one-question request flow: steps, validation, budget, dates, review and submit", async () => {
  const runtimeErrors = [];
  const virtualConsole = new VirtualConsole();
  virtualConsole.on("jsdomError", error => runtimeErrors.push(error.message));
  const dom = new JSDOM('<div id="root"></div>', { url: "http://localhost/", virtualConsole });
  const doc = dom.window.document;
  let fetchCalls = [];
  let fetchImpl = async url => {
    if (url === "/api/v1/destinations") return { ok: true, json: async () => ({ destinations: [{ id: "dn", city: "Da Nang" }, { id: "hue", name: "Hue" }] }) };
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
  };
  const replacements = {
    window: dom.window, document: doc, navigator: dom.window.navigator,
    HTMLElement: dom.window.HTMLElement, FormData: dom.window.FormData,
    sessionStorage: dom.window.sessionStorage, localStorage: dom.window.localStorage,
    requestAnimationFrame: callback => setTimeout(callback, 0),
    IS_REACT_ACT_ENVIRONMENT: true,
    fetch: async (url, options) => { fetchCalls.push({ url, payload: options?.body ? JSON.parse(options.body) : undefined }); return fetchImpl(url, options); },
  };
  const originals = new Map(Object.keys(replacements).map(key => [key, Object.getOwnPropertyDescriptor(globalThis, key)]));
  for (const [key, value] of Object.entries(replacements)) Object.defineProperty(globalThis, key, { configurable: true, writable: true, value });
  const temp = await mkdtemp(fileURLToPath(new URL("../../../node_modules/.request-form-test-", import.meta.url)));
  const output = join(temp, "HomePage.mjs");
  await build({ entryPoints: [fileURLToPath(new URL("../../pages/HomePage.jsx", import.meta.url))], outfile: output, bundle: true, format: "esm", platform: "node", jsx: "automatic", packages: "external", loader: { ".png": "dataurl", ".jpg": "dataurl", ".svg": "dataurl" }, define: { "import.meta.env.VITE_API_BASE": "undefined" } });
  let root;
  const tick = () => new Promise(resolve => setTimeout(resolve, 10));
  const actOn = async callback => { await act(async () => { callback(); await tick(); }); };
  const field = name => doc.getElementById(name) ?? doc.querySelector(`[name="${name}"]`);
  const fill = async (name, value) => actOn(() => { const control = field(name); assert.ok(control, name); Object.getOwnPropertyDescriptor(Object.getPrototypeOf(control), "value").set.call(control, value); control.dispatchEvent(new dom.window.Event("input", { bubbles: true })); });
  const button = label => [...doc.querySelectorAll("button")].find(node => node.getAttribute("aria-label") === label || node.textContent.replace("‹", "").trim() === label);
  const click = async label => actOn(() => { assert.ok(button(label), label); button(label).click(); });
  const radio = async (name, value) => actOn(() => doc.querySelector(`[name="${name}"][value="${value}"]`).click());
  const enter = async name => actOn(() => field(name).form.requestSubmit());
  const visible = () => [...doc.querySelectorAll(".request-step")].filter(node => !node.hidden).map(node => Number(node.dataset.step));
  const assertStep = (index, message) => {
    assert.deepEqual(visible(), [index], message);
    assert.equal(doc.querySelector(".request-step-count"), null, "The n of 6 step counter is removed");
  };
  const active = () => doc.activeElement?.id || doc.activeElement?.textContent;
  const apiCalls = () => fetchCalls.filter(call => call.url === "/api/v1/requests/validate").length;
  try {
    const { createRoot } = await import("react-dom/client");
    const { MemoryRouter } = await import("react-router-dom");
    const { default: HomePage } = await import(pathToFileURL(output).href);
    root = createRoot(doc.querySelector("#root"));
    await actOn(() => root.render(React.createElement(MemoryRouter, null, React.createElement(HomePage))));
    const form = doc.querySelector("form");
    // The surrounding page is unchanged. Start planning lands on the first form question; no chooser.
    assert.ok(doc.querySelector(".plan-intro"));
    assert.equal(doc.querySelector(".plan-facts"), null, "Three-tick facts list is removed");
    assert.ok(doc.querySelector(".plan-layout .plan-aside"));
    const layoutChildren = [...doc.querySelector(".plan-layout").children];
    assert.ok(layoutChildren[0].classList.contains("plan-aside"), "Sidebar comes before workspace on the left");
    assert.ok(layoutChildren[1].classList.contains("plan-workspace"));
    assert.equal(doc.querySelector("#plan-prep-title").textContent, "Three quick basics");
    assert.match(doc.querySelector(".plan-prep-list").textContent, /1 to 3 days/);
    assert.doesNotMatch(doc.querySelector(".plan-prep-list").textContent, /week or month/);
    assert.equal(doc.querySelector(".page-eyebrow")?.textContent, "Plan a trip");
    assert.equal(doc.querySelector(".plan-outcomes h2").textContent, "What you get");
    assert.equal(doc.querySelector(".trip-progress--sidebar"), null, "HomePage uses horizontal TripProgress bar above .plan-layout");
    const stepItems = [...doc.querySelectorAll(".trip-progress .progress-steps > li")];
    assert.equal(stepItems.length, 3);
    assert.equal(stepItems[1].querySelector("a"), null, "Step 2 is locked before submitting the form");
    assert.equal(stepItems[1].querySelector(".progress-step")?.getAttribute("aria-disabled"), "true");
    assert.equal(stepItems[2].querySelector("a"), null, "Step 3 is locked before choosing an itinerary");
    assert.equal(stepItems[2].querySelector(".progress-step")?.getAttribute("aria-disabled"), "true");
    assert.equal(doc.querySelector(".entry-choice"), null, "Chooser is not rendered");
    assert.equal(doc.querySelector("#trip-describe-panel"), null, "Describe-the-trip panel is not rendered");
    assert.equal(button("Fill in the form"), undefined);
    assert.equal(button("Describe the trip"), undefined);
    assert.equal(button("Switch to describing"), undefined);
    assert.ok(form, "The form is visible immediately");
    assert.equal(doc.querySelector("#trip-form-panel").hidden, false);

    // Five screens, one visible question, Back only after the first.
    assert.equal(form.querySelectorAll(".request-step").length, 5);
    assertStep(0);
    assert.equal(active(), "departureLocation");
    assert.equal(doc.querySelector("#request-step-0 h2").textContent, "Where are you traveling?");
    assert.equal(button("Back"), undefined);
    assert.equal(button("Next").type, "submit");

    // Current-step validation only; no API until the final review.
    await click("Next");
    assertStep(0, "Empty departure stays on the first question");
    assert.equal(field("departureLocation").getAttribute("aria-invalid"), "true");
    assert.equal(doc.getElementById("departureLocation-error").textContent, "This field is required.");
    assert.equal(doc.querySelector("#travelerCount-error"), null, "Later steps are not validated yet");
    await fill("departureLocation", "Hue");
    assert.equal(doc.querySelector(".boarding-pass-route-value").textContent.replace(/\s+/g, " ").trim(), "Hue to Not added yet", "Boarding pass updates live as the route is typed");
    assert.equal(field("departureLocation").placeholder, "e.g. Hồ Chí Minh");
    assert.equal(doc.querySelector('label[for="departureLocation"]').textContent, "Departing from");
    assert.equal(field("destination").placeholder, "e.g. Huế");
    assert.equal(doc.querySelector('label[for="destination"]').textContent, "Destination");
    assert.equal(field("destination").hasAttribute("list"), false, "No supported-city dropdown on the destination input");
    assert.equal(doc.querySelector("datalist"), null);
    assert.equal(doc.getElementById("destination-hint").textContent, "Skip it and we'll suggest destinations based on your trip.");
    assert.doesNotMatch(form.textContent, /we will suggest places/i, "Old destination copy is gone");
    assert.equal(button("Not sure yet"), undefined);
    await fill("destination", "Somewhere");
    await fill("destination", "");
    assert.equal(doc.querySelectorAll(".request-route .field").length, 2);
    await enter("departureLocation");
    assertStep(1, "Blank destination is allowed");
    assert.equal(field("destination").value, "");
    const placesAnswer = doc.querySelector(".boarding-pass-route-value");
    assert.equal(placesAnswer.textContent.replace(/\s+/g, " ").trim(), "Hue to Not added yet");
    assert.ok(placesAnswer.querySelector("svg[aria-hidden='true']"), "The places history uses a plane instead of an arrow");
    assert.equal(placesAnswer.textContent.includes("→"), false);

    // Start date picker plus 1..maxDays length cards; pre-filled defaults when starting fresh.
    assert.equal(field("startDate").type, "date");
    assert.equal(field("startDate").lang, "en-GB");
    assert.ok(doc.querySelector("#request-step-1 .request-date-grid > .request-span"));
    assert.equal(field("endDate").type, "hidden");
    assert.equal(doc.querySelector('label[for="startDate"]').textContent.replace("*", ""), "Start date");
    assert.equal(doc.querySelector('[name="periodMode"]'), null, "The By month option is removed");
    assert.equal(field("month"), null);
    assert.equal(field("startDate").min, today);
    assert.equal(field("startDate").max, startMax);
    assert.equal(field("startDate").value, today, "Start date defaults to today");
    assert.equal(field("durationDays").value, "2", "Duration days defaults to 2");
    assert.equal(field("endDate").value, addDaysIso(today, 1), "End date defaults to tomorrow");
    assert.equal(doc.querySelector(".request-date-prefill-note"), null);
    assert.equal(button("Tomorrow"), undefined);
    assert.equal(button("Next weekend"), undefined);
    assert.equal(doc.getElementById("request-step-1-hint"), null);
    assert.equal(active(), "startDate");
    let pickerCalls = 0;
    field("startDate").showPicker = () => { pickerCalls += 1; };
    await click("Open calendar for Start date");
    assert.equal(pickerCalls, 1);
    assert.equal(active(), "startDate");
    await fill("startDate", "");
    await click("Next");
    assertStep(1, "Empty startDate triggers required validation");
    assert.equal(doc.getElementById("startDate-error").textContent, "This field is required.");
    await fill("startDate", startCross);
    const dayCards = [...doc.querySelectorAll("#request-step-1 .request-choice")];
    assert.equal(doc.querySelector("#request-step-1 [role='radiogroup']").getAttribute("aria-labelledby"), "durationDays-label");
    assert.deepEqual(dayCards.map(node => node.getAttribute("role")), ["radio", "radio", "radio"]);
    assert.deepEqual(dayCards.map(node => node.textContent.replace(/\s+/g, " ").trim()), ["1 day", "2 days", "3 days"]);
    await actOn(() => dayCards[MAX_TRIP_DAYS - 1].click());
    assert.equal(field("durationDays").value, String(MAX_TRIP_DAYS));
    await actOn(() => dayCards[MAX_TRIP_DAYS - 1].dispatchEvent(new dom.window.KeyboardEvent("keydown", { key: "ArrowLeft", bubbles: true, cancelable: true })));
    assert.equal(field("durationDays").value, String(MAX_TRIP_DAYS - 1));
    assert.equal(dayCards[MAX_TRIP_DAYS - 2].getAttribute("aria-checked"), "true");
    await actOn(() => dayCards[MAX_TRIP_DAYS - 2].click());
    await actOn(() => dayCards[MAX_TRIP_DAYS - 1].click());
    assert.equal(field("endDate").value, endCross, "End date is start + (n-1) days");
    assert.equal(doc.querySelector("#request-step-1 .request-question-hint.request-span").textContent, formatReturnLabel(endCross));
    // Changing the start date keeps the chosen length and recomputes the end date.
    const laterStart = addDaysIso(startCross, 1);
    await fill("startDate", laterStart);
    assert.equal(field("durationDays").value, String(MAX_TRIP_DAYS));
    assert.equal(field("endDate").value, addDaysIso(laterStart, MAX_TRIP_DAYS - 1));
    await fill("startDate", startCross);
    assert.equal(field("endDate").value, endCross);
    await click("Next");
    assertStep(2);

    // Travelers: default 2 travelers, 1/2/3 stay hidden input, 4+ group reveals number input >= 4.
    assert.equal(field("travelerCount").value, "2");
    assert.equal(field("travelerCount").type, "hidden");
    assert.equal(doc.querySelector("#request-step-2 [role='radiogroup']").getAttribute("aria-labelledby"), "travelerCount-label");
    assert.deepEqual([...doc.querySelectorAll("#request-step-2 .request-choice")].map(node => node.getAttribute("aria-checked")), ["false", "true", "false", "false"]);
    await actOn(() => [...doc.querySelectorAll("#request-step-2 .request-choice")][1].click());
    assert.equal(field("travelerCount").value, "2");
    assert.equal(field("travelerCount").type, "hidden");
    assert.equal([...doc.querySelectorAll("#request-step-2 .request-choice")][1].getAttribute("aria-checked"), "true");
    await click("4+ group");
    assert.equal(field("travelerCount").type, "number");
    assert.equal(field("travelerCount").min, "4");
    assert.equal(field("travelerCount").value, "4");
    await fill("travelerCount", "7");
    assert.deepEqual([...doc.querySelectorAll("#request-step-2 .request-choice")].map(node => node.getAttribute("aria-checked")), ["false", "false", "false", "true"]);

    // Budget: auto-suggested default for 7 travelers x 3 days, tier chips, per-person hint, live comma formatting, whole-million snapping, no scope toggle.
    assert.ok(doc.querySelector(".budget-suggestion-box"));
    assert.equal(doc.querySelector(".budget-suggestion-label")?.textContent, "Suggested group budget");
    assert.equal(doc.querySelectorAll(".budget-tier-chip").length, 3);
    assert.equal(field("budgetAmount").value, "26,000,000");
    assert.equal(doc.querySelector('[data-testid="budget-tier-suggested"]')?.classList.contains("is-selected"), true);
    assert.equal(doc.querySelector(".budget-per-person-hint")?.textContent, "~3,714,286 VND / traveler");
    await actOn(() => doc.querySelector('[data-testid="budget-tier-economical"]').click());
    assert.equal(field("budgetAmount").value, "18,000,000");
    assert.equal(doc.querySelector('[data-testid="budget-tier-economical"]')?.classList.contains("is-selected"), true);
    await fill("budgetAmount", "");
    assert.equal(field("budgetAmount").value, "");
    assert.equal(field("budgetScope").value, "group");
    assert.equal(doc.querySelector(".request-scope-segmented"), null);
    assert.equal(field("budgetSlider").value, "1000000");
    assert.equal(field("budgetSlider").name, "");
    assert.equal(field("budgetSlider").getAttribute("aria-valuetext"), "Budget not set");
    assert.equal(new FormData(form).has("budgetSlider"), false);
    await click("Next");
    assertStep(2);
    assert.equal(doc.getElementById("budgetAmount-error").textContent, "This field is required.");
    await actOn(() => field("budgetSlider").dispatchEvent(new dom.window.KeyboardEvent("keyup", { key: "Home", bubbles: true })));
    assert.equal(field("budgetAmount").value, "1,000,000");
    await fill("budgetAmount", "");
    await actOn(() => field("budgetSlider").dispatchEvent(new dom.window.Event("pointerup", { bubbles: true })));
    assert.equal(field("budgetAmount").value, "1,000,000");
    await fill("budgetSlider", "7000000");
    assert.equal(field("budgetAmount").value, "7,000,000");
    assert.equal(field("budgetSlider").getAttribute("aria-valuetext"), "7,000,000 VND");
    await fill("budgetAmount", "2234567");
    assert.equal(field("budgetSlider").value, "2000000");
    // Standard slider range is 1,000,000..80,000,000 VND (step 1,000,000).
    assert.equal(field("budgetSlider").min, "1000000");
    assert.equal(field("budgetSlider").max, "80000000");
    assert.equal(field("budgetSlider").step, "1000000");
    assert.equal(doc.querySelector(".budget-range-labels").textContent, "1,000,000 VND80,000,000 VND");
    await fill("budgetAmount", "45,678,901");
    assert.equal(field("budgetSlider").max, "80000000");
    assert.equal(field("budgetSlider").value, "45000000");
    await fill("budgetSlider", "80000000");
    assert.equal(field("budgetAmount").value, "80,000,000");
    assert.equal(buildPayload(new FormData(form)).budget.amount, 80000000);
    await fill("budgetAmount", "79,999,999");
    assert.equal(field("budgetSlider").value, "79000000");
    // A larger exact amount is still valid and widens the range instead of being capped, snapping to whole millions.
    await fill("budgetAmount", "123,456,789");
    assert.equal(field("budgetSlider").max, "123456789");
    assert.equal(field("budgetSlider").value, "123000000");
    assert.equal(buildPayload(new FormData(form)).budget.amount, 123000000);
    await fill("budgetSlider", "12000000");
    assert.equal(field("budgetAmount").value, "12,000,000");
    assert.equal(field("budgetSlider").max, "123456789", "Sliding must not shrink its own range");
    await fill("budgetAmount", "");
    assert.equal(field("budgetSlider").max, "80000000", "Clearing the amount returns to the standard range");
    assert.equal(field("budgetSlider").getAttribute("aria-valuetext"), "Budget not set");
    for (const invalid of ["-1", "1.5", "abc", "1,00", "9007199254740992"]) {
      await fill("budgetAmount", invalid);
      assert.equal(field("budgetAmount").value, invalid, "Invalid input is kept, not rewritten");
      assert.ok(clientErrors(new FormData(form)).budgetAmount);
    }
    await click("Next");
    assertStep(2, "Invalid budget blocks Next");
    await fill("budgetAmount", "999000");
    assert.equal(clientErrors(new FormData(form)).budgetAmount, "Enter at least 1,000,000 VND.");
    await click("Next");
    assertStep(2, "Budget below 1,000,000 stays on this question");
    await fill("budgetAmount", "1000000");
    await fill("budgetAmount", "7654000");
    assert.equal(field("budgetAmount").value, "7,654,000", "Comma formatting happens live on input");
    assert.equal(field("budgetSlider").max, "80000000");
    assert.equal(apiCalls(), 0, "No API call before the final review");
    await click("Next");

    // Merged optional Step 3: Interests, Trip pace, Notes textarea -> Review.
    assertStep(3);
    assert.equal(doc.querySelector("#request-step-3 h2").textContent, "What kind of trip should we prioritize?");
    assert.equal(doc.querySelector("#request-step-3 .request-optional").textContent, "Optional");
    assert.equal(doc.querySelectorAll("#request-step-3 .choice-indicator--check").length, 4);
    assert.equal(doc.querySelectorAll("#request-step-3 .choice-indicator--check svg").length, 4);
    assert.equal(doc.querySelectorAll("#request-step-3 .choice-indicator--radio").length, 3);
    assert.ok(doc.getElementById("styleCultural"));
    assert.ok(doc.body.textContent.includes("Select all that apply · Optional"));
    assert.ok(doc.body.textContent.includes("Choose one"));
    const paceLabelEl = doc.getElementById("tripPace-label");
    const interestsGroupEl = doc.querySelector("#request-step-3 .request-choices-style--chips");
    assert.ok(paceLabelEl && interestsGroupEl);
    assert.ok((paceLabelEl.compareDocumentPosition(interestsGroupEl) & dom.window.Node.DOCUMENT_POSITION_FOLLOWING) !== 0, "Trip pace renders before Interests in Step 3");
    const hintBtn = doc.querySelector('[data-testid="notes-hint-trigger"]');
    const hintTooltip = doc.getElementById("notes-hint-tooltip");
    assert.ok(hintBtn && hintTooltip);
    assert.equal(hintBtn.getAttribute("aria-expanded"), "false");
    assert.equal(hintTooltip.classList.contains("is-open"), false);
    await actOn(() => hintBtn.click());
    assert.equal(hintBtn.getAttribute("aria-expanded"), "true");
    assert.equal(hintTooltip.classList.contains("is-open"), true);
    await actOn(() => hintBtn.click());
    assert.equal(hintBtn.getAttribute("aria-expanded"), "false");
    assert.equal(hintTooltip.classList.contains("is-open"), false);
    assert.equal(doc.querySelector(".preference-tag-groups"), null, "Quick preferences tags removed from Step 3");
    assert.equal(doc.querySelector(".wizard-skip-btn"), null, "Skip optional button removed from Step 3");
    // Boarding pass shows all 4 answers with answered steps editable and current step active.
    assert.equal(doc.querySelectorAll("#request-thread-list .request-thread-pair").length, 4);
    assert.equal(doc.querySelector(".boarding-pass-title")?.textContent, "Boarding pass");
    assert.equal(doc.querySelector(".boarding-pass-status")?.textContent, "DRAFT");
    assert.equal(doc.querySelector(".boarding-pass-answer.is-current .boarding-pass-answer-label")?.textContent, "TRAVEL STYLE");
    assert.equal(doc.querySelector(".wizard-summary-note")?.textContent, "Review your answers before continuing.");
    const threadItems = [...doc.querySelectorAll(".request-thread-item")];
    assert.equal(threadItems.length, 3);
    const placesItem = threadItems.find(node => node.textContent.includes("Where are you traveling"));
    assert.ok(placesItem);
    await actOn(() => placesItem.click());
    assertStep(0, "Clicking an answered summary item opens that question for editing");
    await click("Next");
    assertStep(3, "Thread edit from step 3 returns to step 3");
    assert.equal(doc.getElementById("request-step-3-hint"), null);
    const draft = field("tripDescription");
    assert.equal(draft.tagName, "TEXTAREA");
    assert.equal(draft.getAttribute("rows"), "3");
    assert.equal(draft.name, "additionalRequirements");
    assert.equal(draft.maxLength, ADDITIONAL_REQUIREMENTS_MAX);
    assert.equal(draft.value, "");
    assert.equal(doc.getElementById("request-describe-count").textContent, `0/${ADDITIONAL_REQUIREMENTS_MAX}`);
    assert.match(draft.placeholder, /Avoid spicy food.*taxis & short walks/i);
    assert.equal(doc.querySelector(".request-draft-note"), null, "No draft-only note");
    await click("Next");
    assertStep(4, "Next advances cleanly from optional Step 3 to Review (Step 4)");
    await click("Back");
    assertStep(3);
    await actOn(() => {
      doc.querySelector('[name="interest"][value="culture"]').click();
      doc.querySelector('[name="interest"][value="nature"]').click();
    });
    await fill("tripDescription", "We love seafood.\nOne of us is an older adult.");
    assert.equal(doc.getElementById("request-describe-count").textContent, `${"We love seafood.\nOne of us is an older adult.".length}/${ADDITIONAL_REQUIREMENTS_MAX}`);
    assert.ok(draft.getAttribute("aria-describedby").includes("request-describe-count"));
    assert.equal(doc.querySelector(".request-draft-note"), null);
    await click("Next");
    assertStep(4);
    assert.equal(field("tripDescription").value, "We love seafood.\nOne of us is an older adult.", "Next keeps the draft");
    await click("Back");
    assert.equal(field("tripDescription").value, "We love seafood.\nOne of us is an older adult.", "Back keeps the draft");
    await click("Next");

    // Review summary with tripId + tripName input, draft shown as prose, Edit returns to the right step and focuses control.
    assertStep(4);
    assert.ok(doc.querySelector(".review-trip-name-box"));
    assert.match(field("tripId").value, /^trip-[a-z0-9]{8}$/);
    assert.equal(field("tripName").value, defaultTripName({ departureLocation: "Hue", startDate: startCross }));
    assert.equal(field("tripName").maxLength, TRIP_NAME_MAX);
    const rows = () => Object.fromEntries([...doc.querySelectorAll(".request-review > div")].map(row => [row.querySelector("dt").textContent, row.querySelector("dd").textContent]));
    assert.deepEqual(rows(), {
      "Leaving from": "Hue",
      "Going to": "Not chosen. We'll suggest destinations based on your trip.",
      When: `${showDate(startCross)} – ${showDate(endCross)} · ${MAX_TRIP_DAYS} days`,
      Travelers: "7 travelers",
      Budget: "7,000,000 VND",
      "Travel style": "Culture, Nature",
      "Trip pace": "Balanced",
      "Extra description": "We love seafood.\nOne of us is an older adult.",
    });
    assert.equal(doc.querySelector(".wizard-summary-panel"), null, "Summary panel is hidden on review step");
    assert.equal(doc.querySelector(".request-draft-note, #request-review-draft-note"), null, "Draft-only note is removed");
    assert.equal(form.querySelector("details"), null, "Advanced options drawer is removed");
    for (const name of ["characteristics", "maxDistanceKm", "maxTravelTimeMinutes", "appliesTo", "transportation", "diningPreferred"]) assert.equal(field(name), null, name);
    assert.equal(form.querySelector("[name='description'], [name='prompt'], [name='tripDescription']"), null);
    assert.equal(new FormData(form).get("additionalRequirements"), "We love seafood.\nOne of us is an older adult.");
    await click("Edit style");
    assertStep(3);
    assert.equal(active(), "styleCultural", "Edit style focuses #styleCultural");
    await click("Back to review");
    assertStep(4);
    await click("Edit description");
    assertStep(3);
    assert.equal(active(), "tripDescription", "Edit description focuses #tripDescription");
    await fill("tripDescription", "We love seafood and prefer taxis.");
    await click("Back to review");
    assertStep(4);
    assert.equal(rows()["Extra description"], "We love seafood and prefer taxis.");
    await click("Edit travelers");
    assertStep(2);
    assert.equal(field("travelerCount").value, "7");
    // Editing Step 2 keeps Step 2's question & answer visible AND highlighted as active, and keeps Step 3 visible!
    const currentThreadItem = doc.querySelector(".wizard-summary-panel .request-thread-item.is-current");
    assert.ok(currentThreadItem, "Answered active question stays rendered as .request-thread-item.is-current");
    assert.equal(currentThreadItem.getAttribute("aria-current"), "step");
    assert.ok(currentThreadItem.textContent.includes("Who is going"));
    assert.equal([...doc.querySelectorAll(".wizard-summary-panel .request-thread-item")].some(node => node.textContent.includes("What kind of trip should we prioritize")), true, "Step 3 remains visible in summary panel when editing Step 2");
    assert.equal(button("Back to review").type, "submit");
    await click("Back to review");
    assertStep(4);
    await click("Edit dates");
    await click("Back to review");
    assert.equal(rows().When, `${showDate(startCross)} – ${showDate(endCross)} · ${MAX_TRIP_DAYS} days`);
    assert.equal(doc.querySelector(".wizard-substeps"), null, "6-pill sub-step bar is removed");
    // Back/Next keeps every earlier answer, including the draft.
    for (let index = 3; index >= 0; index -= 1) { await click("Back"); assertStep(index); }
    assert.equal(field("departureLocation").value, "Hue");
    await click("Next");
    assertStep(1);
    // Editing an earlier thread answer returns to the question we left, and reached later steps remain editable.
    const threadItem = [...doc.querySelectorAll(".request-thread-item")].find(node => node.textContent.includes("Where are you traveling"));
    assert.ok(threadItem);
    assert.equal([...doc.querySelectorAll(".request-thread-item")].some(node => node.textContent.includes("Who is going")), true, "Reached answers stay visible in the summary panel");
    await actOn(() => threadItem.click());
    assertStep(0);
    assert.equal(button("Back to review"), undefined);
    await click("Next");
    assertStep(1, "Thread edit returns to the dates question we left");
    for (let index = 2; index <= 4; index += 1) { await click("Next"); assertStep(index); }
    assert.equal(field("budgetAmount").value, "7,000,000");
    assert.equal(field("budgetSlider").value, "7000000");
    assert.equal(field("tripDescription").value, "We love seafood and prefer taxis.");

    // Editing from review still validates the edited question before returning.
    await click("Edit departure");
    assertStep(0);
    assert.equal(active(), "departureLocation");
    await fill("departureLocation", "   ");
    await click("Back to review");
    assertStep(0, "Whitespace departure is rejected");
    assert.equal(field("departureLocation").getAttribute("aria-invalid"), "true");
    await fill("departureLocation", "Hue");
    await click("Back to review");
    assertStep(4);
    assert.equal(apiCalls(), 0);

    // A destination 422 stays on review with one short message: no field error, no city list.
    const longMessage = "Destination is not supported by the current dataset. Choose one of: Da Nang, Hue.";
    fetchImpl = async url => {
      if (String(url).startsWith("/api/v1/requests/budget-suggestion")) {
        return { ok: true, json: async () => computeFallbackBudgetSuggestion() };
      }
      return { ok: false, status: 422, json: async () => ({ detail: { errors: [{ loc: ["preferences", "destination"], msg: longMessage }], missing: [], conflicts: [], messages: [longMessage] } }) };
    };
    await click("Edit destination");
    await fill("destination", "Atlantis");
    await click("Back to review");
    await click("Create itinerary");
    assert.equal(apiCalls(), 1);
    assertStep(4, "Unsupported destination stays on review");
    assert.equal(doc.getElementById("destination-error"), null, "No destination error under the field");
    assert.equal(field("destination").hasAttribute("aria-invalid"), false);
    assert.equal(doc.getElementById("request-form-error").textContent, "We couldn't plan a trip to that destination. Edit it or skip it to get suggestions.");
    assert.equal(doc.querySelectorAll(".error").length, 1, "The message is shown once");
    assert.doesNotMatch(form.textContent, /Choose one of/, "The supported-city list is never rendered");
    assert.equal(active(), "request-form-error");
    await click("Edit destination");
    await fill("destination", "");
    await click("Back to review");
    assertStep(4, "Clearing the destination while editing returns to review");
    fetchImpl = async url => {
      if (String(url).startsWith("/api/v1/requests/budget-suggestion")) return { ok: true, json: async () => computeFallbackBudgetSuggestion() };
      return { ok: false, status: 422, json: async () => ({ detail: { errors: [{ loc: ["body", "budget", "amount"], msg: "Budget too large." }] } }) };
    };
    await click("Create itinerary");
    assertStep(2);
    assert.equal(active(), "budgetAmount");
    await click("Back to review");

    fetchImpl = async url => {
      if (String(url).startsWith("/api/v1/requests/budget-suggestion")) return { ok: true, json: async () => computeFallbackBudgetSuggestion() };
      return { ok: false, status: 422, json: async () => ({ detail: { missing: ["travelers.count"] } }) };
    };
    await click("Create itinerary");
    assertStep(2, "Server-missing traveler count returns to travelers");
    assert.equal(active(), "travelerCount");
    await click("Back to review");
    fetchImpl = async url => {
      if (String(url).startsWith("/api/v1/requests/budget-suggestion")) return { ok: true, json: async () => computeFallbackBudgetSuggestion() };
      return { ok: false, status: 422, json: async () => ({ detail: { messages: ["Dates conflict with the destination season."] } }) };
    };
    await click("Create itinerary");
    assertStep(4, "Form-level errors stay on review");
    assert.equal(active(), "request-form-error");
    assert.equal(doc.getElementById("request-form-error").textContent, "Dates conflict with the destination season.");
    fetchImpl = async url => {
      if (String(url).startsWith("/api/v1/requests/budget-suggestion")) return { ok: true, json: async () => computeFallbackBudgetSuggestion() };
      throw new TypeError("network down");
    };
    await click("Create itinerary");
    assertStep(4);
    assert.equal(doc.getElementById("request-form-error").textContent, "Could not send the request.");
    // Server errors for fields the form does not show become a visible request-level message.
    fetchImpl = async url => {
      if (String(url).startsWith("/api/v1/requests/budget-suggestion")) return { ok: true, json: async () => computeFallbackBudgetSuggestion() };
      return { ok: false, status: 422, json: async () => ({ detail: { errors: [{ loc: ["body", "limits", "maxDistanceKm"], msg: "Distance must be positive." }] } }) };
    };
    await click("Create itinerary");
    assertStep(4);
    assert.equal(doc.getElementById("request-form-error").textContent, "Distance must be positive.");
    assert.equal(active(), "request-form-error");

    fetchImpl = async url => {
      if (String(url).startsWith("/api/v1/requests/budget-suggestion")) return { ok: true, json: async () => computeFallbackBudgetSuggestion() };
      return { ok: false, status: 422, json: async () => ({ detail: { errors: [{ loc: ["body", "additionalRequirements"], msg: "Extra description must be 500 characters or fewer." }] } }) };
    };
    await click("Create itinerary");
    assertStep(3, "additionalRequirements errors return to Step 3 (Style & Notes)");
    assert.equal(doc.getElementById("additionalRequirements-error").textContent, "Extra description must be 500 characters or fewer.");
    assert.equal(active(), "tripDescription");
    await click("Back to review");

    // Successful final submit sends the exact contract payload once.
    await fill("tripName", "Hue Seafood Getaway");
    const payload = buildPayload(new FormData(form));
    assert.deepEqual(payload, {
      tripId: field("tripId").value,
      tripName: "Hue Seafood Getaway",
      travelPeriod: { startDate: startCross, endDate: endCross },
      durationDays: MAX_TRIP_DAYS,
      departureLocation: "Hue",
      travelers: { count: 7 },
      budget: { amount: 7000000, currency: "VND", scope: "group" },
      preferences: { interests: [{ type: "culture" }, { type: "nature" }] },
      additionalRequirements: "We love seafood and prefer taxis.",
    });
    fetchImpl = async url => {
      if (String(url).startsWith("/api/v1/requests/budget-suggestion")) return { ok: true, json: async () => computeFallbackBudgetSuggestion() };
      return { ok: true, json: async () => ({ valid: true, data: payload }) };
    };
    fetchCalls = [];
    await click("Create itinerary");
    assert.deepEqual(fetchCalls, [{ url: "/api/v1/requests/validate", payload }]);
    assert.deepEqual(JSON.parse(sessionStorage.getItem("tpva-travel-request")), payload);
    assert.equal(JSON.parse(sessionStorage.getItem("tpva-travel-request")).additionalRequirements, "We love seafood and prefer taxis.");
    assert.equal(sessionStorage.getItem("tpva-wizard-draft"), null, "Wizard draft is cleared on submit");

    // Returning to Step 1 after completing the form unlocks Step 2 and hydrates saved answers.
    await actOn(() => root.unmount());
    root = createRoot(doc.querySelector("#root"));
    await actOn(() => root.render(React.createElement(MemoryRouter, null, React.createElement(HomePage))));
    assertStep(4, "Returning after submit opens the review screen with saved answers");
    assert.equal(field("tripName").value, "Hue Seafood Getaway");
    const hydratedRows = Object.fromEntries([...doc.querySelectorAll(".request-review > div")].map(row => [row.querySelector("dt").textContent, row.querySelector("dd").textContent]));
    assert.equal(hydratedRows["Leaving from"], "Hue");
    assert.equal(hydratedRows.Travelers, "7 travelers");
    assert.equal(hydratedRows.Budget, "7,000,000 VND");
    assert.equal(hydratedRows["Travel style"], "Culture, Nature");
    assert.equal(hydratedRows["Trip pace"], "Balanced");
    assert.equal(hydratedRows["Extra description"], "We love seafood and prefer taxis.");
    const unlockedSteps = [...doc.querySelectorAll(".trip-progress .progress-steps > li")];
    assert.equal(unlockedSteps[1].querySelector("a")?.getAttribute("href"), "/results", "Step 2 unlocks after submitting");
    assert.equal(unlockedSteps[2].querySelector("a"), null, "Step 3 stays locked until a plan is selected");
    const hydratedForm = doc.querySelector("form");

    // Clear resets to the first question with fresh defaults and re-locks Step 2.
    await click("Clear form");
    assert.equal(hydratedForm.isConnected, false);
    assert.equal(sessionStorage.getItem("tpva-travel-request"), null);
    assert.equal(sessionStorage.getItem("tpva-wizard-draft"), null);
    assert.equal(doc.querySelectorAll(".trip-progress .progress-steps > li")[1].querySelector("a"), null, "Step 2 re-locks on Clear form");
    const clean = doc.querySelector("form");
    assertStep(0);
    assert.equal(active(), "departureLocation");
    for (const name of ["departureLocation", "destination", "mustVisitLocations", "tripDescription"]) assert.equal(field(name).value, "", name);
    assert.equal(field("startDate").value, today);
    assert.equal(field("durationDays").value, "2");
    assert.equal(field("endDate").value, addDaysIso(today, 1));
    assert.equal(field("travelerCount").value, "2");
    assert.equal(field("budgetAmount").value, "5,000,000");
    assert.equal(field("budgetSlider").value, "5000000");
    assert.equal(field("budgetSlider").max, "80000000");
    assert.equal(field("budgetSlider").getAttribute("aria-valuetext"), "5,000,000 VND");
    assert.equal(clean.querySelector('[name="periodMode"]'), null);
    assert.equal(clean.querySelector(".request-draft-note"), null);
    assert.equal(doc.getElementById("request-describe-count").textContent, `0/${ADDITIONAL_REQUIREMENTS_MAX}`);
    assert.equal(clean.querySelector(".completion-label").textContent, "0% complete");
    assert.equal(button("Back"), undefined);

    // Cross-route draft persistence: editing mid-wizard saves tpva-wizard-draft and remounting restores it.
    await fill("departureLocation", "Ha Noi");
    await click("Next");
    await fill("startDate", startCross);
    await actOn(() => [...doc.querySelectorAll("#request-step-1 .request-choice")][MAX_TRIP_DAYS - 1].click());
    await click("Next");
    assert.ok(sessionStorage.getItem("tpva-wizard-draft"), "Wizard draft saved during navigation");
    await actOn(() => root.unmount());
    root = createRoot(doc.querySelector("#root"));
    await actOn(() => root.render(React.createElement(MemoryRouter, null, React.createElement(HomePage))));
    assertStep(2, "Remounting restores mid-wizard step from tpva-wizard-draft");
    assert.equal(field("departureLocation").value, "Ha Noi");
    assert.equal(field("startDate").value, startCross);
    await click("4+ group");
    await fill("travelerCount", "6");
    await fill("budgetAmount", "70123456");
    await click("Next");
    await click("Next");
    assertStep(4);
    const custom = buildPayload(new FormData(doc.querySelector("form")));
    assert.deepEqual(custom, {
      tripId: field("tripId").value,
      tripName: defaultTripName({ departureLocation: "Ha Noi", startDate: startCross }),
      travelPeriod: { startDate: startCross, endDate: endCross },
      durationDays: MAX_TRIP_DAYS,
      departureLocation: "Ha Noi",
      travelers: { count: 6 },
      budget: { amount: 70000000, currency: "VND", scope: "group" },
    });
    assert.equal(custom.preferences?.destination, undefined, "Skipped destination is omitted, never filled in");
    assert.equal(field("budgetSlider").value, "70000000");

    // Quick example fills valid defaults and jumps straight to Review; pace selector updates payload cleanly.
    await click("Clear form");
    assertStep(0);
    await actOn(() => doc.querySelector('[data-testid="quick-example-danang-2d"]').click());
    assertStep(4, "Quick example jumps to Review");
    const exampleRows = Object.fromEntries([...doc.querySelectorAll(".request-review > div")].map(row => [row.querySelector("dt").textContent, row.querySelector("dd").textContent]));
    assert.equal(exampleRows["Leaving from"], "Hồ Chí Minh");
    assert.equal(exampleRows["Going to"], "Đà Nẵng");
    assert.equal(exampleRows["Trip pace"], "Balanced");
    await click("Edit pace");
    assertStep(3);
    assert.equal(doc.activeElement?.getAttribute("data-testid"), "trip-pace-balanced");
    await actOn(() => doc.querySelector('[data-testid="trip-pace-relaxed"]').click());
    await click("Back to review");
    assertStep(4);
    const relaxedPayload = buildPayload(new FormData(doc.querySelector("form")));
    assert.equal(relaxedPayload.preferences.destination, "Đà Nẵng");
    assert.match(relaxedPayload.additionalRequirements, /^Trip pace: Relaxed/);
    assert.equal(Object.hasOwn(relaxedPayload, "tripPace"), false);

    // New trip on the current page resets the mounted form instead of leaving stale answers behind.
    const oldForm = doc.querySelector("form");
    await actOn(() => dom.window.dispatchEvent(new dom.window.CustomEvent("tpva-trip-reset")));
    assert.equal(oldForm.isConnected, false);
    assert.equal(sessionStorage.getItem("tpva-wizard-draft"), null);
    assertStep(0);
    assert.equal(active(), "departureLocation");
    assert.equal(field("departureLocation").value, "");
    assert.equal(field("destination").value, "");
    assert.equal(doc.querySelector(".boarding-pass-route-value").textContent.replace(/\s+/g, " ").trim(), "Not added yet to Not added yet");
    assert.deepEqual(runtimeErrors, [], "Uncaught DOM runtime errors must fail this test");
  } finally {
    if (root) await act(async () => root.unmount());
    await rm(temp, { recursive: true, force: true });
    dom.window.close();
    for (const [key, descriptor] of originals) { if (descriptor) Object.defineProperty(globalThis, key, descriptor); else delete globalThis[key]; }
  }
});

test("M1 Step 3 mustVisitLocations: boarding pass, review row, Edit focus, and payload", async () => {
  const runtimeErrors = [];
  const virtualConsole = new VirtualConsole();
  virtualConsole.on("jsdomError", error => runtimeErrors.push(error.message));
  const dom = new JSDOM('<div id="root"></div>', { url: "http://localhost/", virtualConsole });
  const doc = dom.window.document;
  const replacements = {
    window: dom.window, document: doc, navigator: dom.window.navigator,
    HTMLElement: dom.window.HTMLElement, FormData: dom.window.FormData,
    sessionStorage: dom.window.sessionStorage, localStorage: dom.window.localStorage,
    requestAnimationFrame: callback => setTimeout(callback, 0),
    IS_REACT_ACT_ENVIRONMENT: true,
    fetch: async (url) => {
      if (String(url).startsWith("/api/v1/requests/budget-suggestion")) {
        return { ok: true, json: async () => computeFallbackBudgetSuggestion() };
      }
      return { ok: true, json: async () => ({ valid: true }) };
    },
  };
  const originals = new Map(Object.keys(replacements).map(key => [key, Object.getOwnPropertyDescriptor(globalThis, key)]));
  for (const [key, value] of Object.entries(replacements)) Object.defineProperty(globalThis, key, { configurable: true, writable: true, value });
  const temp = await mkdtemp(fileURLToPath(new URL("../../../node_modules/.request-form-test-", import.meta.url)));
  const output = join(temp, "TravelFormMustVisit.mjs");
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
  try {
    const { default: TravelForm } = await import(pathToFileURL(output).href);
    const { createRoot } = await import("react-dom/client");
    const { MemoryRouter } = await import("react-router-dom");
    root = createRoot(doc.querySelector("#root"));
    await actOn(() => root.render(React.createElement(MemoryRouter, null, React.createElement(TravelForm))));

    await fill("departureLocation", "Hồ Chí Minh");
    await fill("destination", "Đà Lạt");
    await click("Next");
    await click("Next");
    await click("Next");

    await fill("mustVisitLocations", "Hồ Xuân Hương, Chợ Đà Lạt");
    assert.match(doc.querySelector(".boarding-pass-answer.is-current")?.textContent || "", /Must-visit: Hồ Xuân Hương, Chợ Đà Lạt/);

    await click("Next");
    const rows = Object.fromEntries([...doc.querySelectorAll(".request-review > div")].map(row => [row.querySelector("dt").textContent, row.querySelector("dd").textContent]));
    assert.equal(rows["Must-visit places"], "Hồ Xuân Hương, Chợ Đà Lạt");

    const payload = buildPayload(new FormData(doc.querySelector("form")));
    assert.deepEqual(payload.preferences.mustVisitLocations, ["Hồ Xuân Hương", "Chợ Đà Lạt"]);

    await click("Edit must-visit");
    assert.equal(doc.activeElement?.id, "mustVisitLocations", "Edit must-visit focuses #mustVisitLocations");
    assert.deepEqual(runtimeErrors, []);
  } finally {
    if (root) await act(async () => root.unmount());
    await rm(temp, { recursive: true, force: true });
    dom.window.close();
    for (const [key, descriptor] of originals) { if (descriptor) Object.defineProperty(globalThis, key, descriptor); else delete globalThis[key]; }
  }
});

test("Start planning goes straight to the first form question; old describe routes redirect", async () => {
  const runtimeErrors = [];
  const virtualConsole = new VirtualConsole();
  virtualConsole.on("jsdomError", error => runtimeErrors.push(error.message));
  const dom = new JSDOM('<div id="root"></div>', { url: "http://localhost/", virtualConsole });
  const doc = dom.window.document;
  const replacements = {
    window: dom.window, document: doc, navigator: dom.window.navigator,
    HTMLElement: dom.window.HTMLElement, FormData: dom.window.FormData, Image: dom.window.Image,
    sessionStorage: dom.window.sessionStorage, localStorage: dom.window.localStorage,
    matchMedia: query => ({ matches: /prefers-reduced-motion:\s*reduce/.test(query), media: query, addListener() {}, removeListener() {}, addEventListener() {}, removeEventListener() {}, dispatchEvent: () => false }),
    requestAnimationFrame: callback => setTimeout(callback, 0),
    IS_REACT_ACT_ENVIRONMENT: true,
    fetch: async () => ({ ok: true, json: async () => ({ destinations: [] }) }),
  };
  const originals = new Map(Object.keys(replacements).map(key => [key, Object.getOwnPropertyDescriptor(globalThis, key)]));
  for (const [key, value] of Object.entries(replacements)) Object.defineProperty(globalThis, key, { configurable: true, writable: true, value });
  if (replacements.matchMedia) dom.window.matchMedia = replacements.matchMedia;
  dom.window.scrollTo = () => {};
  const temp = await mkdtemp(fileURLToPath(new URL("../../../node_modules/.request-form-test-", import.meta.url)));
  const output = join(temp, "App.mjs");
  await build({
    entryPoints: [fileURLToPath(new URL("../../App.jsx", import.meta.url))],
    outfile: output, bundle: true, format: "esm", platform: "node", jsx: "automatic", packages: "external",
    loader: { ".png": "dataurl", ".jpg": "dataurl", ".svg": "dataurl" },
    define: { "import.meta.env.VITE_API_BASE": "undefined" },
  });
  let root;
  const tick = () => new Promise(resolve => setTimeout(resolve, 10));
  const actOn = async callback => { await act(async () => { callback(); await tick(); }); };
  try {
    const { default: App } = await import(pathToFileURL(output).href);
    const { createRoot } = await import("react-dom/client");
    const { MemoryRouter } = await import("react-router-dom");
    root = createRoot(doc.querySelector("#root"));

    await actOn(() => root.render(React.createElement(MemoryRouter, { initialEntries: ["/welcome"] }, React.createElement(App))));
    const start = [...doc.querySelectorAll("a")].find(node => node.textContent.includes("Start planning"));
    assert.ok(start, "Welcome has Start planning");
    assert.equal(start.getAttribute("href"), "/");
    await actOn(() => start.click());
    assert.equal(doc.querySelector(".entry-choice"), null, "Chooser is not rendered after Start planning");
    assert.equal(doc.querySelector("#trip-describe-panel"), null);
    assert.ok(doc.getElementById("departureLocation"), "First form question is visible");
    assert.equal(doc.querySelector("#request-step-0 h2")?.textContent, "Where are you traveling?");
    assert.equal(doc.activeElement?.id, "departureLocation");

    for (const path of ["/describe", "/describe/anything"]) {
      await actOn(() => root.render(React.createElement(MemoryRouter, { initialEntries: [path] }, React.createElement(App))));
      assert.equal(doc.querySelector(".welcome-page"), null, `${path} does not 404 or stay on welcome`);
      assert.equal(doc.querySelector(".entry-choice"), null, `${path} does not show the chooser`);
      assert.ok(doc.getElementById("departureLocation"), `${path} redirects to the form`);
      assert.equal(doc.querySelector("#request-step-0 h2")?.textContent, "Where are you traveling?");
    }
    assert.deepEqual(runtimeErrors, [], "Uncaught DOM runtime errors must fail this test");
  } finally {
    if (root) await act(async () => root.unmount());
    await rm(temp, { recursive: true, force: true });
    dom.window.close();
    for (const [key, descriptor] of originals) { if (descriptor) Object.defineProperty(globalThis, key, descriptor); else delete globalThis[key]; }
  }
});

test("M1 Step 3 mustVisitLocations: boarding pass, review row, Edit focus, and payload", async () => {
  const runtimeErrors = [];
  const virtualConsole = new VirtualConsole();
  virtualConsole.on("jsdomError", error => runtimeErrors.push(error.message));
  const dom = new JSDOM('<div id="root"></div>', { url: "http://localhost/", virtualConsole });
  const doc = dom.window.document;
  const replacements = {
    window: dom.window, document: doc, navigator: dom.window.navigator,
    HTMLElement: dom.window.HTMLElement, FormData: dom.window.FormData,
    sessionStorage: dom.window.sessionStorage, localStorage: dom.window.localStorage,
    requestAnimationFrame: callback => setTimeout(callback, 0),
    IS_REACT_ACT_ENVIRONMENT: true,
    fetch: async (url) => {
      if (String(url).startsWith("/api/v1/requests/budget-suggestion")) {
        return { ok: true, json: async () => computeFallbackBudgetSuggestion() };
      }
      return { ok: true, json: async () => ({ valid: true }) };
    },
  };
  const originals = new Map(Object.keys(replacements).map(key => [key, Object.getOwnPropertyDescriptor(globalThis, key)]));
  for (const [key, value] of Object.entries(replacements)) Object.defineProperty(globalThis, key, { configurable: true, writable: true, value });
  const temp = await mkdtemp(fileURLToPath(new URL("../../../node_modules/.request-form-test-", import.meta.url)));
  const output = join(temp, "TravelFormMustVisit.mjs");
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
  try {
    const { default: TravelForm } = await import(pathToFileURL(output).href);
    const { createRoot } = await import("react-dom/client");
    const { MemoryRouter } = await import("react-router-dom");
    root = createRoot(doc.querySelector("#root"));
    await actOn(() => root.render(React.createElement(MemoryRouter, null, React.createElement(TravelForm))));

    await fill("departureLocation", "Hồ Chí Minh");
    await fill("destination", "Đà Lạt");
    await click("Next");
    await click("Next");
    await click("Next");

    await fill("mustVisitLocations", "Hồ Xuân Hương, Chợ Đà Lạt");
    assert.match(doc.querySelector(".boarding-pass-answer.is-current")?.textContent || "", /Must-visit: Hồ Xuân Hương, Chợ Đà Lạt/);

    await click("Next");
    const rows = Object.fromEntries([...doc.querySelectorAll(".request-review > div")].map(row => [row.querySelector("dt").textContent, row.querySelector("dd").textContent]));
    assert.equal(rows["Must-visit places"], "Hồ Xuân Hương, Chợ Đà Lạt");

    const payload = buildPayload(new FormData(doc.querySelector("form")));
    assert.deepEqual(payload.preferences.mustVisitLocations, ["Hồ Xuân Hương", "Chợ Đà Lạt"]);

    await click("Edit must-visit");
    assert.equal(doc.activeElement?.id, "mustVisitLocations", "Edit must-visit focuses #mustVisitLocations");
    assert.deepEqual(runtimeErrors, []);
  } finally {
    if (root) await act(async () => root.unmount());
    await rm(temp, { recursive: true, force: true });
    dom.window.close();
    for (const [key, descriptor] of originals) { if (descriptor) Object.defineProperty(globalThis, key, descriptor); else delete globalThis[key]; }
  }
});
