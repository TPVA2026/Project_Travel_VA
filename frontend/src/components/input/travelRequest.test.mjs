import assert from "node:assert/strict";
import { ADDITIONAL_REQUIREMENTS_MAX, MUST_VISIT_MAX_ITEMS, MUST_VISIT_ITEM_MAX, parseMustVisitInput, MAX_TRIP_DAYS, MAX_TRAVELERS, REVIEW_STEP, DEFAULT_DURATION_DAYS, DEFAULT_TRAVELER_COUNT, TRIP_NAME_MAX, generateTripId, defaultTripName, formatPerPersonHint, computeFallbackBudgetSuggestion, TRIP_PACES, DEFAULT_TRIP_PACE, PREFERENCE_TAG_GROUPS, hasPreferenceSentence, togglePreferenceSentence, formatTripTitleFromValues, extractPaceFromRequirements, buildPayload, clientErrors, valueErrors, progressOf, normalizeBudgetInput, formatBudgetInput, inclusiveDays, isSoloTravelerCount, serverFieldErrors, localTodayIso, localYearMonth, addDaysIso, addYearsIso, addMonthsYm, startDateBounds, tripLimitHint, isValidTripDays, endDateFromLength, formatReturnLabel, resolveTripPeriod } from "./travelRequest.js";

function form(entries) {
  const data = new FormData();
  for (const [key, value] of Object.entries(entries)) {
    if (Array.isArray(value)) value.forEach((item) => data.append(key, item));
    else data.append(key, value);
  }
  return data;
}

const today = localTodayIso();
const validEnd = addDaysIso(today, MAX_TRIP_DAYS - 1);
const currentMonth = localYearMonth();
const nextMonth = addMonthsYm(currentMonth, 1);
const valid = {
  periodMode: "dates",
  startDate: today,
  durationDays: String(MAX_TRIP_DAYS),
  endDate: validEnd,
  departureLocation: "Ho Chi Minh City",
  travelerCount: "2",
  budgetAmount: "8000000",
  budgetScope: "group",
  interest: ["sightseeing"],
  sightseeingPriority: "1",
};

const withLists = form(valid);
withLists.append("transportation", "taxi");
withLists.append("transportation", "walking");
withLists.append("diningPreferred", "hải sản");
const payload = buildPayload(withLists);
assert.deepEqual(payload.preferences.transportation, ["taxi", "walking"]);
assert.deepEqual(payload.preferences.dining.preferred, ["hải sản"]);
assert.equal(payload.travelPeriod.startDate, today);
assert.equal(payload.durationDays, MAX_TRIP_DAYS);
assert.equal(payload.budget.currency, "VND");
assert.deepEqual(payload.preferences.interests, [{ type: "sightseeing", priority: 1 }]);
assert.equal(clientErrors(form(valid)).durationDays, undefined);

assert.equal(clientErrors(form({ ...valid, durationDays: "", endDate: "" })).durationDays, "This field is required.");

assert.equal(
  valueErrors(form({ ...valid, maxTravelTimeMinutes: "0", appliesTo: "daily" })).maxTravelTimeMinutes,
  "Travel time must be at least 1 minute.",
);
assert.equal(valueErrors(form({ ...valid, departureLocation: "" })).departureLocation, undefined);
assert.equal(clientErrors(form({ periodMode: "dates" })).departureLocation, "This field is required.");

// Departure stays required and is trimmed; a skipped or blank destination is omitted, never guessed.
const trimmed = buildPayload(form({ ...valid, departureLocation: "  Ho Chi Minh City  ", destination: "   " }));
assert.equal(trimmed.departureLocation, "Ho Chi Minh City");
assert.equal(Object.hasOwn(trimmed.preferences, "destination"), false);
const noPreferences = buildPayload(form({ ...valid, interest: [], sightseeingPriority: "" }));
assert.equal(noPreferences.preferences, undefined);
assert.equal(buildPayload(form({ ...valid, destination: " Da Nang " })).preferences.destination, "Da Nang");

const bad = clientErrors(form({ ...valid, endDate: addDaysIso(today, -1), departureLocation: "  " }));
assert.equal(bad.endDate, "End date must be on or after the start date.");
assert.equal(bad.departureLocation, "This field is required.");

// Simplified UI: selecting interests never invents a priority.
const simple = form(valid);
simple.delete("sightseeingPriority");
assert.deepEqual(buildPayload(simple).preferences.interests, [{ type: "sightseeing" }]);
assert.deepEqual(clientErrors(simple), {});

// Blank optional details stay unspecified; core requirements remain enforced.
simple.delete("interest");
assert.equal(buildPayload(simple).preferences, undefined);
assert.equal(buildPayload(simple).limits, undefined);
simple.delete("budgetScope");
assert.equal(clientErrors(simple).budgetScope, "This field is required.");

assert.equal(REVIEW_STEP, 4);
assert.equal(progressOf(), 0);
assert.equal(progressOf(0, 0), 0);
assert.equal(progressOf(1, 1), 25);
assert.equal(progressOf(2, 2), 50);
assert.equal(progressOf(3, 3), 75);
assert.equal(progressOf(4, 4), 100);
assert.equal(progressOf(1, 4), 75, "Editing an earlier step after review stays below 100%");
assert.equal(progressOf(REVIEW_STEP, 3), 100);
assert.equal(progressOf(REVIEW_STEP, 4), 100);

assert.equal(formatBudgetInput("5000000"), "5,000,000");
assert.equal(formatBudgetInput("3987654"), "3,000,000");
assert.equal(formatBudgetInput("22740000"), "22,000,000");
assert.equal(formatBudgetInput("1000000"), "1,000,000");
assert.equal(formatBudgetInput("500"), "500");
assert.equal(normalizeBudgetInput("5,000,000"), "5000000");
assert.equal(normalizeBudgetInput("5.000.000"), "5000000");
assert.equal(normalizeBudgetInput("5 000 000"), "5000000");
assert.equal(normalizeBudgetInput(" 5.000.000 "), "5000000");
assert.equal(normalizeBudgetInput("5, 000, 000"), "5000000");
assert.equal(buildPayload(form({ ...valid, budgetAmount: "5.000.000" })).budget.amount, 5000000);
assert.equal(buildPayload(form({ ...valid, budgetAmount: "5 000 000" })).budget.amount, 5000000);
assert.deepEqual(clientErrors(form({ ...valid, budgetAmount: "5.000.000" })), {});
assert.equal(buildPayload(form({ ...valid, budgetAmount: "5,000,000" })).budget.amount, 5000000);
assert.equal(buildPayload(form({ ...valid, budgetAmount: "3987654" })).budget.amount, 3000000);
assert.equal(clientErrors(form({ ...valid, budgetAmount: "500" })).budgetAmount, "Enter at least 1,000,000 VND.");
assert.equal(clientErrors(form({ ...valid, budgetAmount: "999999" })).budgetAmount, "Enter at least 1,000,000 VND.");
assert.deepEqual(clientErrors(form({ ...valid, budgetAmount: "1000000" })), {});
assert.deepEqual(clientErrors(form({ ...valid, budgetAmount: "2000000" })), {});
assert.deepEqual(clientErrors(form({ ...valid, budgetAmount: "5,000,000" })), {});
assert.equal(formatBudgetInput("0"), "0");
for (const invalid of ["5,00,000", "-1", "1.5", "abc"]) {
  assert.equal(formatBudgetInput(invalid), invalid);
  assert.ok(valueErrors(form({ ...valid, budgetAmount: invalid })).budgetAmount);
}
assert.equal(clientErrors(form({ ...valid, budgetAmount: "" })).budgetAmount, "This field is required.");

assert.equal(clientErrors(form({ ...valid, budgetAmount: "   " })).budgetAmount, "This field is required.");

assert.equal(valueErrors(form({ ...valid, travelerCount: "0" })).travelerCount, "Traveler count must be at least 1.");
assert.equal(valueErrors(form({ ...valid, travelerCount: String(MAX_TRAVELERS + 1) })).travelerCount, `Traveler count must be ${MAX_TRAVELERS} or fewer.`);
assert.equal(valueErrors(form({ ...valid, travelerCount: String(MAX_TRAVELERS) })).travelerCount, undefined);
for (const value of ["0x10", "1e3", "+1", "9007199254740993"]) {
  assert.ok(clientErrors(form({ ...valid, budgetAmount: value })).budgetAmount);
}

// Optional fields follow the same limits as the backend schema.
{
  const data = new FormData();
  data.set("maxDistanceKm", "0");
  assert.equal(Boolean(valueErrors(data).maxDistanceKm), true);
  data.set("maxDistanceKm", "0.5");
  assert.equal(valueErrors(data).maxDistanceKm, undefined);
  data.set("characteristics", "x".repeat(81));
  assert.equal(Boolean(valueErrors(data).characteristics), true);
  data.set("characteristics", "older adults, children");
  assert.equal(valueErrors(data).characteristics, undefined);
}

{
  const data = form({ ...valid, characteristics: "older adults\nchildren, vegetarian" });
  assert.deepEqual(buildPayload(data).travelers.characteristics, ["older adults", "children", "vegetarian"]);
}

// Calendar values: ISO only, real dates, inclusive civil-day count, Bangkok local today.
assert.equal(inclusiveDays("2031-12-30", "2032-01-02"), 4);
assert.equal(inclusiveDays("2028-02-28", "2028-03-01"), 3);
assert.equal(inclusiveDays("2026-03-28", "2026-03-30"), 3);
assert.equal(inclusiveDays("2026-12-15", "2026-12-12"), null);
assert.equal(inclusiveDays("2026-02-30", "2026-03-01"), null);
assert.equal(valueErrors(form({ ...valid, startDate: "2026-02-30" })).startDate, "Use a full date (YYYY-MM-DD).");
assert.equal(valueErrors(form({ ...valid, startDate: "12/11/2026" })).startDate, "Use a full date (YYYY-MM-DD).");
assert.equal(valueErrors(form({ ...valid, startDate: "not-a-date", endDate: today })).startDate, "Use a full date (YYYY-MM-DD).");
assert.equal(valueErrors(form({ ...valid, startDate: "2099-01-01", endDate: "2099-01-31" })).startDate, "Start date must be within 1 year from today.");
assert.equal(clientErrors(form({ ...valid, startDate: "2099-01-01", endDate: "2099-01-31" })).startDate, "Start date must be within 1 year from today.");

assert.equal(MAX_TRIP_DAYS, 3);
assert.equal(tripLimitHint(), "Up to 3 days");
assert.deepEqual(startDateBounds(), { min: today, max: addYearsIso(today, 1) });
assert.equal(endDateFromLength(today, 1), today);
assert.equal(endDateFromLength(today, MAX_TRIP_DAYS), validEnd);
assert.equal(isValidTripDays(1), true);
assert.equal(isValidTripDays(3), true);
assert.equal(isValidTripDays(0), false);
assert.equal(isValidTripDays(-1), false);
assert.equal(isValidTripDays(4), false);
assert.equal(isValidTripDays("abc"), false);
assert.equal(isValidTripDays("1.5"), false);
assert.equal(isValidTripDays(Number.NaN), false);
assert.equal(isValidTripDays(""), false);

assert.equal(valueErrors(form({ ...valid, startDate: addDaysIso(today, -1), endDate: today })).startDate, "Start date can't be in the past.");
assert.equal(valueErrors(form({ ...valid, startDate: addDaysIso(addYearsIso(today, 1), 1) })).startDate, "Start date must be within 1 year from today.");
assert.equal(valueErrors(form({ ...valid, startDate: today, endDate: addDaysIso(today, -1) })).endDate, "End date must be on or after the start date.");
assert.equal(valueErrors(form({ ...valid, startDate: today, endDate: addDaysIso(today, MAX_TRIP_DAYS) })).endDate, `Choose an end date within ${MAX_TRIP_DAYS} days of the start date.`);
assert.equal(valueErrors(form({ ...valid, startDate: today, endDate: addDaysIso(today, MAX_TRIP_DAYS - 1) })).endDate, undefined);
assert.equal(clientErrors(form(valid)).startDate, undefined);
assert.equal(clientErrors(form(valid)).endDate, undefined);

// Invalid, zero, negative and non-numeric lengths.
for (const length of ["0", "-1", "4", "abc", "NaN", "1.5", "-2", "3e1"]) {
  assert.equal(
    valueErrors(form({ ...valid, durationDays: length, endDate: "" })).durationDays,
    `Choose 1 to ${MAX_TRIP_DAYS} days.`,
    `durationDays ${length} is rejected`,
  );
  assert.throws(
    () => buildPayload(form({ ...valid, durationDays: length, endDate: "" })),
    /today or later and at most 3 days/,
  );
}

// Duration cards are the source of truth: end is start + (n-1).
{
  const byLength = buildPayload(form({ ...valid, durationDays: "2", endDate: "1999-01-01" }));
  assert.deepEqual(byLength.travelPeriod, { startDate: today, endDate: addDaysIso(today, 1) });
  assert.equal(byLength.durationDays, 2);
}

// Crossing a month or year boundary is allowed when the inclusive length stays within maxDays.
{
  const startCross = (() => {
    const lastThis = addDaysIso(`${addMonthsYm(currentMonth, 1)}-01`, -1);
    return lastThis >= today ? lastThis : addDaysIso(`${addMonthsYm(currentMonth, 2)}-01`, -1);
  })();
  const endCross = addDaysIso(startCross, MAX_TRIP_DAYS - 1);
  assert.ok(startCross.slice(0, 7) !== endCross.slice(0, 7), "fixture crosses a month");
  const cross = form({ ...valid, startDate: startCross, durationDays: String(MAX_TRIP_DAYS), endDate: endCross });
  assert.deepEqual(clientErrors(cross), {});
  const crossed = buildPayload(cross);
  assert.equal(crossed.durationDays, MAX_TRIP_DAYS);
  assert.deepEqual(crossed.travelPeriod, { startDate: startCross, endDate: endCross });
}
{
  const startYear = "2026-12-31";
  const start = startYear >= today ? startYear : today;
  if (start === "2026-12-31") {
    const yearCross = form({ ...valid, startDate: start, durationDays: "3" });
    const payload = buildPayload(yearCross);
    assert.deepEqual(payload.travelPeriod, { startDate: "2026-12-31", endDate: "2027-01-02" });
    assert.equal(payload.durationDays, 3);
  }
}

// Asia/Bangkok date math: late evening UTC is already the next calendar day in Bangkok.
{
  const bangkokNextDay = new Date("2026-11-11T17:00:00Z"); // 00:00 12 Nov in Asia/Bangkok
  assert.equal(localTodayIso(bangkokNextDay), "2026-11-12");
  const stillEleventh = new Date("2026-11-11T16:59:00Z"); // 23:59 11 Nov in Bangkok
  assert.equal(localTodayIso(stillEleventh), "2026-11-11");
  assert.equal(addDaysIso("2026-11-30", 1), "2026-12-01");
  assert.equal(formatReturnLabel("2026-11-16"), "Returns Mon, 16 Nov");
  // A YYYY-MM-DD must not be read as UTC midnight and then shifted back in local time.
  assert.equal(endDateFromLength("2026-11-12", 3), "2026-11-14");
}

// buildPayload never sends a past start or a range longer than maxDays.
{
  const safe = buildPayload(form(valid));
  assert.ok(safe.durationDays >= 1 && safe.durationDays <= MAX_TRIP_DAYS);
  assert.ok(safe.travelPeriod.startDate >= today);
  assert.ok(safe.travelPeriod.endDate <= addDaysIso(safe.travelPeriod.startDate, MAX_TRIP_DAYS - 1));
  assert.equal("month" in safe.travelPeriod, false);
  assert.throws(() => buildPayload(form({ ...valid, startDate: addDaysIso(today, -1) })), /today or later/);
  assert.throws(() => buildPayload(form({ ...valid, durationDays: "", endDate: addDaysIso(today, 10) })), /at most 3 days/);
  assert.equal(resolveTripPeriod(form({ ...valid, startDate: addDaysIso(today, -1) })), null);
}

// Optional additionalRequirements: trim, omit when blank, enforce the 500-character limit.
{
  const data = form({ ...valid, additionalRequirements: "  We prefer taxis.  " });
  assert.equal(buildPayload(data).additionalRequirements, "We prefer taxis.");
  assert.equal(valueErrors(data).additionalRequirements, undefined);
}
{
  const data = form({ ...valid, additionalRequirements: "   " });
  assert.equal(buildPayload(data).additionalRequirements, undefined);
  assert.equal("additionalRequirements" in buildPayload(data), false);
}
{
  const data = form(valid);
  assert.equal("additionalRequirements" in buildPayload(data), false);
}
{
  const tooLong = "x".repeat(ADDITIONAL_REQUIREMENTS_MAX + 1);
  const data = form({ ...valid, additionalRequirements: tooLong });
  assert.equal(
    valueErrors(data).additionalRequirements,
    `Extra description must be ${ADDITIONAL_REQUIREMENTS_MAX} characters or fewer.`,
  );
  const exact = form({ ...valid, additionalRequirements: "x".repeat(ADDITIONAL_REQUIREMENTS_MAX) });
  assert.equal(valueErrors(exact).additionalRequirements, undefined);
  assert.equal(buildPayload(exact).additionalRequirements.length, ADDITIONAL_REQUIREMENTS_MAX);
}

// A server message already shown on a field is not repeated at form level.
{
  const long = "Destination is not supported by the current dataset. Choose one of: Da Nang, Hue.";
  const errors = serverFieldErrors({ detail: { errors: [{ loc: ["preferences", "destination"], msg: long }], missing: [], conflicts: [], messages: [long] } });
  assert.deepEqual(errors, { destination: long });
  const both = serverFieldErrors({ detail: { errors: [{ loc: ["preferences", "destination"], msg: long }], messages: [long, "Dates conflict."] } });
  assert.deepEqual(both, { destination: long, form: "Dates conflict." });
}

// TPVA-53: the form sends what the user chose and never invents destination, scope or costs.
{
  const perPerson = buildPayload(form({ ...valid, budgetScope: "perPerson" }));
  assert.deepEqual(perPerson.budget, { amount: 8000000, currency: "VND", scope: "perPerson" });
  assert.equal(perPerson.travelers.count, 2);

  const skipped = buildPayload(form({ ...valid, destination: "   " }));
  assert.equal(skipped.preferences?.destination, undefined, "A blank destination is omitted, not filled in");

  const typed = buildPayload(form({ ...valid, destination: " hue " }));
  assert.equal(typed.preferences.destination, "hue", "The destination is sent as typed, only trimmed");

  const described = buildPayload(form({ ...valid, additionalRequirements: "Take us to Da Nang by taxi" }));
  assert.equal(described.preferences?.destination, undefined, "Free text never fills the destination");
  assert.equal(described.preferences?.transportation, undefined, "Free text never fills transportation");

  for (const key of ["tripCosts", "transportCost", "accommodationCost"]) {
    assert.equal(Object.hasOwn(perPerson, key), false, `${key} is not sent until the contract is agreed`);
  }
}

// One traveler can only be submitted with a per-person budget.
assert.equal(isSoloTravelerCount("1"), true);
assert.equal(isSoloTravelerCount(" 1 "), true);
assert.equal(isSoloTravelerCount(1), true);
assert.equal(isSoloTravelerCount("01"), true);
assert.equal(isSoloTravelerCount("2"), false);
assert.equal(isSoloTravelerCount(""), false);
assert.equal(isSoloTravelerCount("1.5"), false);
{
  const coerced = buildPayload(form({ ...valid, travelerCount: "1", budgetScope: "group" }));
  assert.equal(coerced.travelers.count, 1);
  assert.equal(coerced.budget.scope, "perPerson", "group is never sent with one traveler");
  const kept = buildPayload(form({ ...valid, travelerCount: "1", budgetScope: "perPerson" }));
  assert.equal(kept.budget.scope, "perPerson");
  const group = buildPayload(form({ ...valid, travelerCount: "2", budgetScope: "group" }));
  assert.equal(group.budget.scope, "group");
}

// Trip pace maps cleanly into additionalRequirements without adding unknown schema keys.
{
  assert.deepEqual(TRIP_PACES.map((item) => item.value), ["relaxed", "balanced", "packed"]);
  assert.equal(DEFAULT_TRIP_PACE, "balanced");
  const balanced = buildPayload(form({ ...valid, tripPace: "balanced" }));
  assert.equal("additionalRequirements" in balanced, false);
  const relaxed = buildPayload(form({ ...valid, tripPace: "relaxed" }));
  assert.match(relaxed.additionalRequirements, /^Trip pace: Relaxed/);
  const packed = buildPayload(form({ ...valid, tripPace: "packed", additionalRequirements: "Prefer morning museums." }));
  assert.equal(packed.additionalRequirements, "Trip pace: Packed (prefer 5-6 distinct sightseeing places per day when feasible, never fewer than 4).\nPrefer morning museums.");
  assert.deepEqual(extractPaceFromRequirements(packed.additionalRequirements), {
    pace: "packed",
    cleanedText: "Prefer morning museums.",
  });
}


// Travel Style x Trip Pace: 48 combinations.
{
  const styles = [
    "sightseeing",
    "culture",
    "nature",
    "relaxation",
  ];

  let count = 0;

  for (let mask = 0; mask < 16; mask++) {
    const selected = styles.filter(
      (_, index) => (mask & (1 << index)) !== 0
    );

    for (const pace of TRIP_PACES) {
      const data = buildPayload(form({
        ...valid,
        interest: selected,
        sightseeingPriority: "",
        tripPace: pace.value,
        additionalRequirements: "Prefer local food.",
      }));

      const actual = (
        data.preferences?.interests ?? []
      ).map(item => item.type);

      assert.deepEqual(actual, selected);

      const extracted = extractPaceFromRequirements(
        data.additionalRequirements ?? ""
      );

      assert.equal(extracted.pace, pace.value);
      assert.equal(
        extracted.cleanedText,
        "Prefer local food."
      );

      assert.equal(data.durationDays, MAX_TRIP_DAYS);
      assert.equal(data.budget.currency, "VND");
      assert.equal(Object.hasOwn(data, "tripPace"), false);

      count++;
    }
  }

  assert.equal(count, 48);
  console.log("PASS: 48 Travel Style x Trip Pace combinations.");
}

// Preference tag groups, sentence toggling respecting 500-char limit, and trip title formatting.
{
  assert.deepEqual(PREFERENCE_TAG_GROUPS.map((g) => g.title), ["Food & dining", "Getting around", "Group & pace"]);
  const tagCount = PREFERENCE_TAG_GROUPS.reduce((sum, g) => sum + g.tags.length, 0);
  assert.ok(tagCount >= 9 && tagCount <= 12);

  const seafood = PREFERENCE_TAG_GROUPS[0].tags[0].sentence;
  const taxi = PREFERENCE_TAG_GROUPS[1].tags[0].sentence;
  let draft = togglePreferenceSentence("Keep afternoons relaxed.", seafood);
  assert.equal(hasPreferenceSentence(draft, seafood), true);
  assert.ok(draft.includes("Keep afternoons relaxed."));

  draft = togglePreferenceSentence(draft, taxi);
  assert.equal(hasPreferenceSentence(draft, seafood), true);
  assert.equal(hasPreferenceSentence(draft, taxi), true);

  draft = togglePreferenceSentence(draft, seafood);
  assert.equal(hasPreferenceSentence(draft, seafood), false);
  assert.equal(hasPreferenceSentence(draft, taxi), true);
  assert.ok(draft.includes("Keep afternoons relaxed."));

  const nearLimit = "a".repeat(ADDITIONAL_REQUIREMENTS_MAX - 5);
  const unchanged = togglePreferenceSentence(nearLimit, seafood);
  assert.equal(unchanged, nearLimit);
  assert.ok(unchanged.length <= ADDITIONAL_REQUIREMENTS_MAX);

  assert.equal(formatTripTitleFromValues({ destination: "Huế", durationDays: "3" }), "Huế · 3 days");
  assert.equal(formatTripTitleFromValues({ departureLocation: "Hồ Chí Minh", destination: "", durationDays: "2" }), "From Hồ Chí Minh · 2 days");
  assert.equal(formatTripTitleFromValues({ departureLocation: "Hà Nội", durationDays: "1" }), "From Hà Nội · 1 day");
}

// TPVA-90: Defaults, tripId/tripName helpers, per-person hint, fallback budget suggestion, and payload fields.
{
  assert.equal(DEFAULT_DURATION_DAYS, "2");
  assert.equal(DEFAULT_TRAVELER_COUNT, "2");
  assert.equal(TRIP_NAME_MAX, 120);

  const generatedId = generateTripId();
  assert.match(generatedId, /^trip-[a-z0-9]{8}$/);
  assert.match(generatedId, /^[A-Za-z0-9_-]+$/);

  const refNow = new Date("2026-12-05T10:00:00Z");
  assert.equal(defaultTripName({ destination: " Huế ", startDate: "2027-01-15" }, refNow), "Huế · 01/2027");
  assert.equal(defaultTripName({ departure: " Hà Nội ", travelMonth: "2027-03" }, refNow), "From Hà Nội · 03/2027");
  assert.equal(defaultTripName({}, refNow), "Trip · 12/2026");
  assert.equal(defaultTripName({ destination: "x".repeat(200) }, refNow).length, TRIP_NAME_MAX);

  assert.equal(formatPerPersonHint("", 2), "");
  assert.equal(formatPerPersonHint("0", 2), "");
  assert.equal(formatPerPersonHint("5000000", 0), "");
  assert.equal(formatPerPersonHint("5,000,000", 1), "");
  assert.equal(formatPerPersonHint("5,000,000", 2), "~2,500,000 VND / traveler");

  const baseFallback = computeFallbackBudgetSuggestion({ destination: "", departure: "", durationDays: 2, travelers: 2 });
  assert.equal(baseFallback.basis, "reference_band");
  assert.equal(baseFallback.currency, "VND");
  assert.equal(baseFallback.recommendedAmountVnd, 5_000_000);
  assert.deepEqual(baseFallback.tiers.map(t => t.id), ["economical", "suggested", "comfortable"]);
  assert.deepEqual(baseFallback.tiers.map(t => t.amountVnd), [3_000_000, 5_000_000, 7_000_000]);
  assert.ok(baseFallback.tiers[0].amountVnd < baseFallback.tiers[1].amountVnd && baseFallback.tiers[1].amountVnd < baseFallback.tiers[2].amountVnd);

  const soloShort = computeFallbackBudgetSuggestion({ destination: "Huế", departure: "Huế", durationDays: 1, travelers: 1 });
  assert.deepEqual(soloShort.tiers.map(t => t.amountVnd), [1_000_000, 2_000_000, 3_000_000]);

  const intercity = computeFallbackBudgetSuggestion({ destination: "Đà Nẵng", departure: "Hà Nội", durationDays: 2, travelers: 2 });
  assert.deepEqual(intercity.tiers.map(t => t.amountVnd), [4_000_000, 7_000_000, 10_000_000]);
  assert.equal(intercity.recommendedAmountVnd, 7_000_000);

  assert.ok(valueErrors(form({ ...valid, tripName: "a".repeat(TRIP_NAME_MAX + 1) })).tripName);
  assert.equal(valueErrors(form({ ...valid, tripName: "a".repeat(TRIP_NAME_MAX) })).tripName, undefined);

  const withIdentity = buildPayload(form({ ...valid, tripId: "  trip-1234abcd  ", tripName: "  Huế Weekend  " }));
  assert.equal(withIdentity.tripId, "trip-1234abcd");
  assert.equal(withIdentity.tripName, "Huế Weekend");
  const withoutIdentity = buildPayload(form(valid));
  assert.equal(Object.hasOwn(withoutIdentity, "tripId"), false);
  assert.equal(Object.hasOwn(withoutIdentity, "tripName"), false);
}

// TPVA-113: parseMustVisitInput, validation limits, and buildPayload preferences.mustVisitLocations.
{
  assert.equal(MUST_VISIT_MAX_ITEMS, 10);
  assert.equal(MUST_VISIT_ITEM_MAX, 120);
  assert.deepEqual(parseMustVisitInput(""), []);
  assert.deepEqual(parseMustVisitInput(" , \n , "), []);
  assert.deepEqual(
    parseMustVisitInput(" Hồ Xuân Hương, Chợ Đà Lạt , hồ xuân hương \n Thung Lũng Tình Yêu , "),
    ["Hồ Xuân Hương", "Chợ Đà Lạt", "Thung Lũng Tình Yêu"],
  );

  const emptyMustVisit = buildPayload(form({ ...valid, interest: [], sightseeingPriority: "", mustVisitLocations: " , \n " }));
  assert.equal(emptyMustVisit.preferences, undefined);

  const withMustVisitOnly = buildPayload(form({
    ...valid,
    interest: [],
    sightseeingPriority: "",
    mustVisitLocations: "Hồ Xuân Hương, Chợ Đà Lạt, hồ xuân hương",
  }));
  assert.deepEqual(withMustVisitOnly.preferences, {
    mustVisitLocations: ["Hồ Xuân Hương", "Chợ Đà Lạt"],
  });

  const tenItems = Array.from({ length: MUST_VISIT_MAX_ITEMS }, (_, i) => `Place ${i + 1}`).join(", ");
  assert.equal(valueErrors(form({ ...valid, mustVisitLocations: tenItems })).mustVisitLocations, undefined);

  const elevenItems = Array.from({ length: MUST_VISIT_MAX_ITEMS + 1 }, (_, i) => `Place ${i + 1}`).join(", ");
  assert.equal(
    valueErrors(form({ ...valid, mustVisitLocations: elevenItems })).mustVisitLocations,
    `Enter at most ${MUST_VISIT_MAX_ITEMS} must-visit places.`,
  );

  const overLengthItem = "x".repeat(MUST_VISIT_ITEM_MAX + 1);
  assert.equal(
    valueErrors(form({ ...valid, mustVisitLocations: overLengthItem })).mustVisitLocations,
    `Each must-visit place must be ${MUST_VISIT_ITEM_MAX} characters or fewer.`,
  );
}
