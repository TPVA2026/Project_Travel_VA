import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import Icon from "../common/Icon.jsx";
import { BusIllustration } from "../common/Illustrations.jsx";
import ProvinceInput from "./ProvinceInput.jsx";
import { fetchBudgetSuggestion, saveTripForResults, validateTravelRequest } from "../../services/api";
import { resetPipelineSession } from "../../services/pipelineSession.js";
import { buildPayload, clientErrors, serverFieldErrors, valueErrors, progressOf, formatBudgetInput, normalizeBudgetInput, inclusiveDays, isSoloTravelerCount, ADDITIONAL_REQUIREMENTS_MAX, MAX_TRIP_DAYS, MAX_TRAVELERS, tripLimitHint, startDateBounds, isValidTripDays, endDateFromLength, formatReturnLabel, formatBangkokDate, isIsoDate, BUDGET_STEP_VND, MIN_BUDGET_VND, minBudgetVndForTravelers, clampBudgetSuggestionToMin, INTERESTS, TRIP_PACES, DEFAULT_TRIP_PACE, paceLabel, extractPaceFromRequirements, localTodayIso, localYearMonth, addDaysIso, REVIEW_STEP, DEFAULT_DURATION_DAYS, DEFAULT_TRAVELER_COUNT, TRIP_NAME_MAX, generateTripId, defaultTripName, formatPerPersonHint, computeFallbackBudgetSuggestion } from "./travelRequest";

// The slider's standard range starts at 3,000,000 VND per traveler up to 80,000,000 VND (widening if needed). It is not a limit on valid budget
// input: a larger exact amount typed by hand widens the range so the slider can show it.
export const BUDGET_SLIDER_MAX = 80_000_000;
const WIZARD_DRAFT_KEY = "tpva-wizard-draft";
const PLACES = 0;
const DATES = 1;
const PARTY = 2;
const STYLE = 3;
const REVIEW = REVIEW_STEP;
const STEP_TITLES = [
  "Where are you traveling?",
  "When are you going?",
  "Who is going, and what's the budget?",
  "What kind of trip should we prioritize?",
  "Your trip, ready to review.",
];
const STEP_PRIMARY_ID = {
  [PLACES]: "departureLocation",
  [DATES]: "startDate",
  [PARTY]: "travelerCount",
  [STYLE]: "styleCultural",
  [REVIEW]: "tripName",
};
const DESCRIPTION_PLACEHOLDER = [
  "We love seafood but would rather avoid spicy food. One of us is an older adult, so an easy pace helps.",
  "Ideally no more than 50 km or about an hour of travel per day.",
].join("\n");
// Which question owns each field, for step validation and error routing.
const FIELD_STEP = {
  departureLocation: PLACES,
  destination: PLACES,
  startDate: DATES, endDate: DATES, durationDays: DATES,
  travelerCount: PARTY,
  budgetAmount: PARTY, budgetScope: PARTY,
  interests: STYLE,
  tripPace: STYLE,
  additionalRequirements: STYLE,
  tripName: REVIEW,
};
const QUICK_EXAMPLES = [
  {
    id: "danang-2d",
    departureLocation: "Hồ Chí Minh",
    destination: "Đà Nẵng",
    offsetDays: 7,
    durationDays: "2",
    travelerCount: "2",
    budgetAmount: 6_000_000,
    budgetScope: "group",
    interests: ["sightseeing", "relaxation"],
    tripPace: "balanced",
  },
  {
    id: "hue-3d",
    departureLocation: "Hồ Chí Minh",
    destination: "Huế",
    offsetDays: 10,
    durationDays: "3",
    travelerCount: "2",
    budgetAmount: 6_000_000,
    budgetScope: "group",
    interests: ["culture", "sightseeing"],
    tripPace: "relaxed",
  },
];

function formatExampleBudget(amount) {
  const value = Number(amount);
  if (Number.isInteger(value) && value >= 1_000_000 && value % 1_000_000 === 0) {
    return `${value / 1_000_000}M VND`;
  }
  return `${formatBudgetInput(String(amount))} VND`;
}

function exampleSummary(example) {
  const interestLabels = INTERESTS
    .filter(([type]) => (example.interests ?? []).includes(type))
    .map(([, label]) => label)
    .join(", ");
  const scopeLabel = example.budgetScope === "perPerson" ? "per person" : "group";
  const dayLabel = Number(example.durationDays) === 1 ? "day" : "days";
  const travelerLabel = Number(example.travelerCount) === 1 ? "traveler" : "travelers";
  return [
    `${example.departureLocation} → ${example.destination}`,
    `${example.durationDays} ${dayLabel}`,
    `${example.travelerCount} ${travelerLabel}`,
    `${formatExampleBudget(example.budgetAmount)} (${scopeLabel})`,
    interestLabels,
    `${paceLabel(example.tripPace || DEFAULT_TRIP_PACE)} pace`,
  ].filter(Boolean).join(" · ");
}
// Shown on review when the destination is skipped; destinations are suggested downstream.
export const NO_DESTINATION = "Not chosen. We'll suggest destinations based on your trip.";
export const DESTINATION_HINT = "Skip it and we'll suggest destinations based on your trip.";
// One short request-level message when the server cannot plan the typed destination.
export const DESTINATION_UNAVAILABLE = "We couldn't plan a trip to that destination. Edit it or skip it to get suggestions.";
const CONTROL_NAME = { interests: "interest" };

function buildFreshValues(now = new Date()) {
  const today = localTodayIso(now);
  const tomorrow = addDaysIso(today, 1);
  const initialFallback = computeFallbackBudgetSuggestion({
    destination: "",
    departure: "",
    durationDays: Number(DEFAULT_DURATION_DAYS),
    travelers: Number(DEFAULT_TRAVELER_COUNT),
  });
  return {
    tripId: generateTripId(),
    tripName: "",
    departureLocation: "",
    destination: "",
    periodType: "dates",
    startDate: today,
    endDate: tomorrow,
    durationDays: DEFAULT_DURATION_DAYS,
    travelMonth: localYearMonth(now),
    flexibleDays: DEFAULT_DURATION_DAYS,
    travelerCount: DEFAULT_TRAVELER_COUNT,
    budgetAmount: formatBudgetInput(String(initialFallback.recommendedAmountVnd)),
    budgetScope: "group",
    interests: [],
    tripPace: DEFAULT_TRIP_PACE,
    additionalRequirements: "",
  };
}

function formatLiveBudget(rawValue, prevValue = "") {
  const raw = String(rawValue ?? "");
  if (raw === "") return "";
  const cleanDigits = raw.replaceAll(",", "");
  const isPlainDigits = /^\d+$/.test(cleanDigits) && Number.isSafeInteger(Number(cleanDigits));
  const isPureDigits = /^\d+$/.test(raw) && Number.isSafeInteger(Number(raw));
  const isExtendedComma = /^\d{1,3}(,\d{3})+\d+$/.test(raw) && Number.isSafeInteger(Number(cleanDigits));
  const isValidComma = /^\d{1,3}(,\d{3})+$/.test(raw) && Number.isSafeInteger(Number(cleanDigits));
  const isBackspacingComma =
    /^\d{1,3}(,\d{3})+$/.test(prevValue) &&
    prevValue.length > raw.length &&
    /^[\d,]+$/.test(raw) &&
    isPlainDigits;
  if (isPureDigits || isExtendedComma || isValidComma || isBackspacingComma) {
    return cleanDigits.replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  }
  return raw;
}

// Server errors for the destination are not shown on the field (no long city list);
// they become one short request-level message instead.
export function hideDestinationErrors(errors) {
  if (!errors.destination) return errors;
  const { destination: _hidden, ...rest } = errors;
  return { ...rest, form: DESTINATION_UNAVAILABLE };
}

// Errors for fields this form no longer shows become one visible request-level message.
export function placeErrors(errors) {
  const placed = {};
  const loose = [];
  for (const [name, message] of Object.entries(errors)) {
    if (name === "form" || name in FIELD_STEP) placed[name] = message;
    else loose.push(message);
  }
  const form = [placed.form, ...loose].filter(Boolean).join(" ");
  if (form) placed.form = form;
  return placed;
}

function stepOf(name) {
  return FIELD_STEP[name] ?? REVIEW;
}

function fieldsOf(step) {
  if (step === DATES) return ["startDate", "durationDays"];
  return Object.keys(FIELD_STEP).filter(name => FIELD_STEP[name] === step);
}

// Formats an ISO calendar date in Asia/Bangkok so the weekday and day never shift.
function showDate(iso, withYear = true) {
  if (!isIsoDate(iso)) return iso || "";
  return formatBangkokDate(iso, { day: "numeric", month: "short", ...(withYear ? { year: "numeric" } : {}) });
}

function days(count) {
  return `${count} ${count === 1 ? "day" : "days"}`;
}

function Field({ label, name, error, bad, required, optional, className, children }) {
  const wrong = Boolean(bad?.[name]);
  return (
    <div className={["field", className].filter(Boolean).join(" ")}>
      {optional ? (
        <div className="field-label-row">
          <label htmlFor={name}>
            {label}
            {required && <span className="req" aria-hidden="true">*</span>}
          </label>
          <span className="field-optional">Optional</span>
        </div>
      ) : (
        <label htmlFor={name}>
          {label}
          {required && <span className="req" aria-hidden="true">*</span>}
        </label>
      )}
      {children}
      {error && (
        <span className={wrong ? "error" : undefined} id={`${name}-error`}>{error}</span>
      )}
    </div>
  );
}

function StepError({ name, error }) {
  return error ? <span className="error" id={`${name}-error`}>{error}</span> : null;
}

// Small line-art marks for each question; decorative only.
const ART = {
  departure: <><path d="M32 52S18 38.5 18 27a14 14 0 0 1 28 0c0 11.5-14 25-14 25Z" /><circle cx="32" cy="27" r="5" /><path d="M14 56c6-3 30-3 36 0" /></>,
  destination: <><circle cx="21" cy="17" r="5" /><path d="M6 52 26 27l9 11 7-8 16 22" /></>,
  calendar: <><rect x="10" y="14" width="44" height="38" rx="5" /><path d="M10 24h44M21 9v9M43 9v9M19 32h4M30 32h4M41 32h4M19 41h4M30 41h4M41 41h4" /></>,
  travelers: <><rect x="12" y="22" width="34" height="28" rx="5" /><path d="M24 22v-5a3 3 0 0 1 3-3h4a3 3 0 0 1 3 3v5M20 22v28M38 22v28" /><circle cx="51" cy="40" r="5" /><path d="M46 52a5 5 0 0 1 10 0" /></>,
  budget: <><path d="M12 20h34a6 6 0 0 1 6 6v20a5 5 0 0 1-5 5H13a5 5 0 0 1-5-5V24a4 4 0 0 1 4-4Z" /><path d="M14 20l26-8 3 8" /><path d="M42 31h10v10H42a5 5 0 0 1 0-10Z" /><circle cx="43" cy="36" r="1.2" /></>,
  describe: <><path d="M12 14h40a5 5 0 0 1 5 5v20a5 5 0 0 1-5 5H30l-11 9v-9h-7a5 5 0 0 1-5-5V19a5 5 0 0 1 5-5Z" /><path d="M19 25h26M19 33h18" /></>,
  style: <><circle cx="32" cy="32" r="8" /><path d="M32 10v8M32 46v8M10 32h8M46 32h8M16 16l6 6M42 42l6 6M48 16l-6 6M22 42l-6 6" /></>,
  review: <><rect x="14" y="22" width="22" height="30" rx="4" /><path d="M21 22v-6h8v6M20 52v4M30 52v4M25 28v18" /><circle cx="48" cy="18" r="5" /><path d="M48 7v3M48 26v3M37 18h3M56 18h3M40.5 10.5l2 2M53.5 23.5l2 2M55.5 10.5l-2 2" /></>,
};

function StepArt({ name }) {
  return (
    <svg className="request-art" viewBox="0 0 64 64" width="64" height="64" aria-hidden="true" focusable="false">
      {ART[name]}
    </svg>
  );
}

function CalendarIcon() {
  return (
    <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true" focusable="false">
      <rect x="3" y="5" width="18" height="16" rx="2" />
      <path d="M3 10h18M8 3v4M16 3v4" />
    </svg>
  );
}

// Side-view plane that points to the destination. Decorative only (labels already describe the route).
function RoutePlane({ className = "request-plane" }) {
  return (
    <svg className={className} viewBox="0 0 24 24" width="24" height="24" aria-hidden="true" focusable="false">
      <path transform="rotate(90 12 12)" d="M21 16v-2l-8-5V3.5c0-.83-.67-1.5-1.5-1.5S10 2.67 10 3.5V9l-8 5v2l8-2.5V19l-2 1.5V22l3.5-1 3.5 1v-1.5L13 19v-5.5l8 2.5z" />
    </svg>
  );
}

function RouteText({ from, to }) {
  return (
    <span className="request-route-text">
      <span>{from}</span>
      <RoutePlane className="request-thread-plane" />
      <span className="visually-hidden"> to </span>
      <span>{to}</span>
    </span>
  );
}

function ChoiceGroup({ labelledBy, label, describedBy, className, value, options, onChange, focusFirst }) {
  function onKeyDown(event) {
    const keys = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 };
    let nextIndex;
    if (event.key === "Home") nextIndex = 0;
    else if (event.key === "End") nextIndex = options.length - 1;
    else if (keys[event.key] != null) {
      const current = options.findIndex(option => option.value === String(value));
      const from = current < 0 ? (keys[event.key] > 0 ? -1 : 0) : current;
      nextIndex = (from + keys[event.key] + options.length) % options.length;
    } else return;
    event.preventDefault();
    onChange(options[nextIndex].value);
    event.currentTarget.querySelectorAll('[role="radio"]')[nextIndex]?.focus();
  }
  const none = value == null || value === "";
  return (
    <div className={className} role="radiogroup" aria-labelledby={labelledBy} aria-label={labelledBy ? undefined : label} aria-describedby={describedBy} onKeyDown={onKeyDown}>
      {options.map((option, index) => {
        const checked = value === option.value;
        return (
          <button
            key={option.value}
            type="button"
            role="radio"
            className="request-choice"
            aria-checked={checked}
            tabIndex={checked || (none && index === 0) ? 0 : -1}
            data-step-focus={focusFirst && index === 0 ? true : undefined}
            onClick={() => onChange(option.value)}
          >
            <span>{option.value} {option.label}</span>
          </button>
        );
      })}
    </div>
  );
}

function readSavedTripRequest() {
  try {
    if (typeof window === "undefined" || !window.sessionStorage) return null;
    const raw = window.sessionStorage.getItem("tpva-travel-request");
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    if (!parsed || typeof parsed !== "object" || !parsed.departureLocation || !parsed.travelPeriod?.startDate) {
      return null;
    }
    return parsed;
  } catch {
    return null;
  }
}

function hydrateFromSaved(saved) {
  if (!saved) return null;
  const countStr = saved.travelers?.count != null ? String(saved.travelers.count) : "";
  const rawAmount = saved.budget?.amount;
  const validAmount = Number.isSafeInteger(Number(rawAmount)) && Number(rawAmount) > 0;
  const amountNum = validAmount ? Number(rawAmount) : 0;
  const minBudget = minBudgetVndForTravelers(countStr);
  const snapped = validAmount ? Math.max(minBudget, Math.floor(amountNum / BUDGET_STEP_VND) * BUDGET_STEP_VND) : minBudget;
  const { pace, cleanedText } = extractPaceFromRequirements(saved.additionalRequirements);
  const savedTripName = String(saved.tripName ?? "");
  return {
    values: {
      tripId: String(saved.tripId ?? "").trim() || generateTripId(),
      tripName: savedTripName,
      departureLocation: String(saved.departureLocation ?? ""),
      destination: String(saved.preferences?.destination ?? ""),
      periodType: "dates",
      startDate: String(saved.travelPeriod?.startDate ?? ""),
      endDate: String(saved.travelPeriod?.endDate ?? ""),
      durationDays: saved.durationDays != null ? String(saved.durationDays) : "",
      travelMonth: localYearMonth(),
      flexibleDays: saved.durationDays != null ? String(saved.durationDays) : DEFAULT_DURATION_DAYS,
      travelerCount: countStr,
      budgetAmount: validAmount ? formatBudgetInput(String(amountNum)) : "",
      budgetScope: isSoloTravelerCount(countStr) ? "perPerson" : "group",
      interests: Array.isArray(saved.preferences?.interests)
        ? saved.preferences.interests.map(item => item?.type).filter(Boolean)
        : [],
      tripPace: pace,
      additionalRequirements: cleanedText,
    },
    budgetSliderValue: snapped,
    budgetSliderMax: Math.max(BUDGET_SLIDER_MAX, amountNum),
    budgetIsSet: validAmount,
    budgetTouched: true,
    tripNameTouched: Boolean(savedTripName.trim()),
    descriptionDraft: cleanedText,
  };
}

function readWizardDraft() {
  try {
    if (typeof window === "undefined" || !window.sessionStorage) return null;
    const raw = window.sessionStorage.getItem(WIZARD_DRAFT_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    if (!parsed || typeof parsed !== "object" || !parsed.values || typeof parsed.values !== "object") {
      return null;
    }
    const step = Number.isInteger(parsed.step) && parsed.step >= PLACES && parsed.step <= REVIEW ? parsed.step : PLACES;
    const reached = Array.isArray(parsed.reached)
      ? parsed.reached.filter(item => Number.isInteger(item) && item >= PLACES && item <= REVIEW)
      : [];
    return {
      fromDraft: true,
      step,
      values: {
        tripId: String(parsed.values.tripId ?? "").trim() || generateTripId(),
        tripName: String(parsed.values.tripName ?? ""),
        departureLocation: String(parsed.values.departureLocation ?? ""),
        destination: String(parsed.values.destination ?? ""),
        periodType: String(parsed.values.periodType ?? "dates"),
        startDate: String(parsed.values.startDate ?? ""),
        endDate: String(parsed.values.endDate ?? ""),
        durationDays: String(parsed.values.durationDays ?? ""),
        travelMonth: String(parsed.values.travelMonth ?? localYearMonth()),
        flexibleDays: String(parsed.values.flexibleDays ?? DEFAULT_DURATION_DAYS),
        travelerCount: String(parsed.values.travelerCount ?? ""),
        budgetAmount: String(parsed.values.budgetAmount ?? ""),
        budgetScope: String(parsed.values.budgetScope ?? "group"),
        interests: Array.isArray(parsed.values.interests) ? parsed.values.interests.map(String) : [],
        tripPace: String(parsed.values.tripPace ?? DEFAULT_TRIP_PACE),
        additionalRequirements: String(parsed.values.additionalRequirements ?? parsed.descriptionDraft ?? ""),
      },
      budgetSliderValue: Number.isFinite(Number(parsed.budgetSliderValue)) ? Number(parsed.budgetSliderValue) : minBudgetVndForTravelers(parsed.values.travelerCount),
      budgetSliderMax: Number.isFinite(Number(parsed.budgetSliderMax)) ? Math.max(BUDGET_SLIDER_MAX, minBudgetVndForTravelers(parsed.values.travelerCount), Number(parsed.budgetSliderMax)) : Math.max(BUDGET_SLIDER_MAX, minBudgetVndForTravelers(parsed.values.travelerCount)),
      budgetIsSet: Boolean(parsed.budgetIsSet),
      budgetTouched: Boolean(parsed.budgetTouched),
      tripNameTouched: Boolean(parsed.tripNameTouched),
      descriptionDraft: String(parsed.descriptionDraft ?? ""),
      reached,
    };
  } catch {
    return null;
  }
}

export default function TravelForm({ onValidated } = {}) {
  const navigate = useNavigate();
  const formRef = useRef(null);
  const [initialData, setInitialData] = useState(() => readWizardDraft() ?? hydrateFromSaved(readSavedTripRequest()));
  const [formSeed, setFormSeed] = useState(() => initialData?.values ?? buildFreshValues());
  const [step, setStep] = useState(() => (initialData?.fromDraft ? initialData.step : (initialData ? REVIEW : 0)));
  const [editing, setEditing] = useState(false);
  const [values, setValues] = useState(() => initialData?.values ?? formSeed);
  const [budgetSuggestion, setBudgetSuggestion] = useState(() => {
    const seed = initialData?.values ?? formSeed;
    return computeFallbackBudgetSuggestion({
      destination: seed.destination,
      departure: seed.departureLocation,
      durationDays: Number(seed.durationDays) || Number(DEFAULT_DURATION_DAYS),
      travelers: Number(seed.travelerCount) || Number(DEFAULT_TRAVELER_COUNT),
    });
  });
  const [budgetSliderValue, setBudgetSliderValue] = useState(() => {
    if (initialData?.budgetSliderValue) return initialData.budgetSliderValue;
    const minBudget = minBudgetVndForTravelers(formSeed.travelerCount);
    const raw = Number(normalizeBudgetInput(formSeed.budgetAmount));
    return Number.isSafeInteger(raw) && raw >= minBudget ? raw : minBudget;
  });
  const [budgetSliderMax, setBudgetSliderMax] = useState(() => initialData?.budgetSliderMax ?? BUDGET_SLIDER_MAX);
  const [budgetIsSet, setBudgetIsSet] = useState(() => initialData?.budgetIsSet ?? Boolean(formSeed.budgetAmount));
  const [formKey, setFormKey] = useState(0);
  const [errors, setErrors] = useState({});
  const [bad, setBad] = useState({});
  const [submitted, setSubmitted] = useState(false);
  const [sending, setSending] = useState(false);
  const [descriptionDraft, setDescriptionDraft] = useState(() => initialData?.descriptionDraft ?? "");
  const [reached, setReached] = useState(() => (
    initialData?.fromDraft
      ? new Set(initialData.reached)
      : (initialData ? new Set([PLACES, DATES, PARTY, STYLE, REVIEW]) : new Set())
  ));
  const [returnStep, setReturnStep] = useState(null);
  const [formErrorFocus, setFormErrorFocus] = useState(0);
  const [focusRequest, setFocusRequest] = useState(null);
  const hasInteractedRef = useRef(Boolean(initialData?.fromDraft));
  const prevBudgetRef = useRef(initialData?.values?.budgetAmount ?? formSeed.budgetAmount ?? "");
  const budgetTouchedRef = useRef(Boolean(initialData?.budgetTouched));
  const tripNameTouchedRef = useRef(Boolean(initialData?.tripNameTouched));

  // Runs after the alert renders, so a request-level error is announced and focusable.
  useEffect(() => {
    if (formErrorFocus > 0) formRef.current?.querySelector("#request-form-error")?.focus();
  }, [formErrorFocus]);

  useEffect(() => {
    const form = formRef.current;
    if (!form) return undefined;

    const scrollFocusedIntoView = () => {
      const focused = document.activeElement;
      if (!focused || !form.contains(focused)) return;
      const scrollRegion = form.querySelector(".wizard-scroll-region");
      if (scrollRegion && !scrollRegion.contains(focused)) return;
      const actions = form.querySelector(".request-actions");
      const viewport = window.visualViewport;
      const viewportHeight = viewport?.height ?? window.innerHeight;
      const barTop = actions?.getBoundingClientRect().top || viewportHeight;
      const headerBottom = 84;
      const bottomClearance = 28;
      const focusedRect = focused.getBoundingClientRect();
      if (!focusedRect.height && !focusedRect.width) return;
      if (focusedRect.bottom > barTop - bottomClearance) {
        window.scrollBy?.(0, focusedRect.bottom - (barTop - bottomClearance));
      } else if (focusedRect.top < headerBottom) {
        window.scrollBy?.(0, focusedRect.top - headerBottom);
      }
    };

    const updateBarMetrics = () => {
      const viewport = window.visualViewport;
      const layoutHeight = window.innerHeight;
      const viewportHeight = viewport?.height ?? layoutHeight;
      const viewportBottom = (viewport?.offsetTop ?? 0) + viewportHeight;
      const keyboardOffset = Math.max(0, Math.round(layoutHeight - viewportBottom));
      const actions = form.querySelector(".request-actions");
      const actionHeight = Math.ceil(actions?.getBoundingClientRect().height ?? 0);
      const shell = form.closest(".shell");
      if (actionHeight > 0 && shell) {
        shell.style.setProperty("--request-actions-height", `${actionHeight}px`);
      }
      if (shell) {
        shell.style.setProperty("--request-keyboard-offset", `${keyboardOffset}px`);
      }
      form.style.setProperty("--request-keyboard-offset", `${keyboardOffset}px`);
      if (keyboardOffset > 80) scrollFocusedIntoView();
    };

    const onFocusIn = () => {
      if (typeof window.requestAnimationFrame === "function") {
        window.requestAnimationFrame(() => {
          updateBarMetrics();
          scrollFocusedIntoView();
        });
      } else {
        updateBarMetrics();
        scrollFocusedIntoView();
      }
    };

    updateBarMetrics();
    const viewport = window.visualViewport;
    const actions = form.querySelector(".request-actions");
    const resizeObserver = typeof ResizeObserver === "function" ? new ResizeObserver(updateBarMetrics) : null;
    if (actions) resizeObserver?.observe(actions);
    window.addEventListener("resize", updateBarMetrics);
    viewport?.addEventListener("resize", updateBarMetrics);
    viewport?.addEventListener("scroll", updateBarMetrics);
    form.addEventListener("focusin", onFocusIn);

    return () => {
      resizeObserver?.disconnect();
      window.removeEventListener("resize", updateBarMetrics);
      viewport?.removeEventListener("resize", updateBarMetrics);
      viewport?.removeEventListener("scroll", updateBarMetrics);
      form.removeEventListener("focusin", onFocusIn);
      const shell = form.closest(".shell");
      shell?.style.removeProperty("--request-actions-height");
      shell?.style.removeProperty("--request-keyboard-offset");
    };
  }, []);

  // "New trip" can fire on the current page; reset the mounted form immediately.
  useEffect(() => {
    const handleTripReset = () => clearForm();
    window.addEventListener("tpva-trip-reset", handleTripReset);
    return () => window.removeEventListener("tpva-trip-reset", handleTripReset);
  }, []);

  useEffect(() => {
    if (!focusRequest) return undefined;
    const section = formRef.current?.querySelector(`[data-step="${focusRequest.step}"]`);
    let control = focusRequest.focusSelector ? section?.querySelector(focusRequest.focusSelector) : null;
    if (control && (control.type === "hidden" || control.disabled)) control = null;
    if (!control && focusRequest.name) {
      const wanted = CONTROL_NAME[focusRequest.name] ?? focusRequest.name;
      control = [...(section?.querySelectorAll(`[data-error-for="${wanted}"], [name="${wanted}"]`) ?? [])]
        .find(node => node.type !== "hidden" && !node.disabled) || null;
    }
    const primary = STEP_PRIMARY_ID[focusRequest.step] ? section?.querySelector(`#${STEP_PRIMARY_ID[focusRequest.step]}`) : null;
    const fallbackPrimary = primary && primary.type !== "hidden" && !primary.disabled ? primary : null;
    (control || section?.querySelector("[data-step-focus]:not([disabled])") || fallbackPrimary)?.focus({ preventScroll: true });
    return undefined;
  }, [focusRequest]);

  useEffect(() => {
    if (formKey > 0 && step === PLACES) formRef.current?.querySelector("#departureLocation")?.focus({ preventScroll: true });
  }, [formKey, step]);

  useEffect(() => {
    if (step !== REVIEW || typeof window === "undefined") return undefined;
    const raf = typeof window.requestAnimationFrame === "function"
      ? window.requestAnimationFrame
      : (cb) => setTimeout(cb, 0);
    const id = raf(() => {
      const reviewSection = formRef.current?.querySelector(`#request-step-${REVIEW}`);
      const progressEl = formRef.current?.querySelector(".request-progress");
      const actionsEl = formRef.current?.querySelector(".request-actions");
      if (!reviewSection) return;
      const targetRect = (progressEl || reviewSection).getBoundingClientRect();
      const footerRect = actionsEl?.getBoundingClientRect();
      if (!targetRect.height || !footerRect?.height) return;
      const overflowBottom = targetRect.bottom - (footerRect.top - 12);
      if (overflowBottom > 0 && typeof window.scrollBy === "function") {
        window.scrollBy({ top: overflowBottom, behavior: "smooth" });
      }
    });
    return () => {
      if (typeof window.cancelAnimationFrame === "function") window.cancelAnimationFrame(id);
      else clearTimeout(id);
    };
  }, [step]);

  useEffect(() => {
    const form = formRef.current;
    if (!form) return;
    const durationEl = form.elements.namedItem("durationDays");
    const endEl = form.elements.namedItem("endDate");
    if (durationEl) durationEl.value = formSeed.durationDays ?? "";
    if (endEl) endEl.value = formSeed.endDate ?? "";
  }, [formKey, formSeed]);

  useEffect(() => {
    if (!hasInteractedRef.current) return;
    try {
      if (typeof window === "undefined" || !window.sessionStorage) return;
      window.sessionStorage.setItem(
        WIZARD_DRAFT_KEY,
        JSON.stringify({
          step,
          values,
          budgetSliderValue,
          budgetSliderMax,
          budgetIsSet,
          budgetTouched: budgetTouchedRef.current,
          tripNameTouched: tripNameTouchedRef.current,
          descriptionDraft,
          reached: [...reached],
        })
      );
    } catch {}
  }, [step, values, budgetSliderValue, budgetSliderMax, budgetIsSet, descriptionDraft, reached]);

  useEffect(() => {
    let cancelled = false;
    const controller = typeof AbortController === "function" ? new AbortController() : null;
    const parsedDays = isValidTripDays(values.durationDays)
      ? Number(values.durationDays)
      : (inclusiveDays(values.startDate, values.endDate) || Number(DEFAULT_DURATION_DAYS));
    const parsedTravelers = Number(values.travelerCount);
    const effectiveTravelers = Number.isInteger(parsedTravelers) && parsedTravelers >= 1
      ? parsedTravelers
      : Number(DEFAULT_TRAVELER_COUNT);

    const applySuggestion = (rawSuggestion) => {
      const minBudget = minBudgetVndForTravelers(effectiveTravelers);
      const nextSuggestion = clampBudgetSuggestionToMin(rawSuggestion, minBudget);
      setBudgetSuggestion(nextSuggestion);
      if (budgetTouchedRef.current) return;
      const rec = Number(nextSuggestion?.recommendedAmountVnd);
      if (!Number.isFinite(rec) || rec < minBudget) return;
      const formatted = formatBudgetInput(String(rec));
      const budgetInput = formRef.current?.elements.namedItem("budgetAmount");
      if (budgetInput && budgetInput.value !== formatted) {
        budgetInput.value = formatted;
      }
      prevBudgetRef.current = formatted;
      setBudgetIsSet(true);
      setBudgetSliderValue(rec);
      setBudgetSliderMax((prevMax) => Math.max(BUDGET_SLIDER_MAX, prevMax, rec));
      setValues((prev) => (prev.budgetAmount === formatted ? prev : { ...prev, budgetAmount: formatted }));
    };

    const fallback = computeFallbackBudgetSuggestion({
      destination: values.destination,
      departure: values.departureLocation,
      durationDays: parsedDays,
      travelers: effectiveTravelers,
    });
    applySuggestion(fallback);

    if (!values.destination.trim() && !values.departureLocation.trim()) {
      return () => {
        cancelled = true;
        controller?.abort();
      };
    }

    fetchBudgetSuggestion({
      destination: values.destination,
      departure: values.departureLocation,
      durationDays: parsedDays,
      travelers: effectiveTravelers,
      signal: controller?.signal,
    })
      .catch(() => null)
      .then((remote) => {
        if (cancelled || !remote || !Array.isArray(remote.tiers)) return;
        applySuggestion(remote);
      });

    return () => {
      cancelled = true;
      controller?.abort();
    };
  }, [values.destination, values.departureLocation, values.durationDays, values.travelerCount]);

  // One traveler is always per person; two or more use a group total.
  function syncBudgetScope(form) {
    const scope = form.elements.namedItem("budgetScope");
    if (!scope) return;
    const count = form.elements.namedItem("travelerCount")?.value;
    scope.value = isSoloTravelerCount(count) ? "perPerson" : "group";
  }

  function refresh(form, resizeBudgetRange = false) {
    syncBudgetScope(form);
    const data = new FormData(form);
    const wrong = submitted ? clientErrors(data) : valueErrors(data);
    setBad(wrong);
    setErrors(wrong);
    const nextBudgetText = String(data.get("budgetAmount") ?? "");
    prevBudgetRef.current = nextBudgetText;
    setValues(prev => ({
      ...prev,
      ...Object.fromEntries(["tripId", "departureLocation", "destination", "startDate", "endDate", "durationDays", "travelerCount", "budgetAmount", "budgetScope", "tripPace", "additionalRequirements"].map(name => [name, String(data.get(name) ?? "")])),
      tripName: tripNameTouchedRef.current ? String(data.get("tripName") ?? "") : "",
      interests: data.getAll("interest"),
    }));
    const minBudget = minBudgetVndForTravelers(data.get("travelerCount"));
    const amount = normalizeBudgetInput(data.get("budgetAmount"));
    const validBudget = /^\d+$/.test(amount) && Number.isSafeInteger(Number(amount));
    setBudgetIsSet(validBudget);
    if (validBudget || amount === "") {
      const snapped = validBudget ? Math.floor(Number(amount) / BUDGET_STEP_VND) * BUDGET_STEP_VND : minBudget;
      setBudgetSliderValue(Math.max(minBudget, snapped));
    }
    if (resizeBudgetRange) setBudgetSliderMax(Math.max(BUDGET_SLIDER_MAX, minBudget, validBudget ? Number(amount) : 0));
  }

  function syncComputedEnd(form) {
    const start = form.elements.namedItem("startDate")?.value;
    const length = form.elements.namedItem("durationDays")?.value;
    const endInput = form.elements.namedItem("endDate");
    if (!endInput) return;
    endInput.value = endDateFromLength(start, length);
  }

  function swapRoute() {
    const form = formRef.current;
    if (!form) return;
    hasInteractedRef.current = true;
    const depEl = form.elements.namedItem("departureLocation");
    const destEl = form.elements.namedItem("destination");
    const prevDep = depEl ? depEl.value : values.departureLocation;
    const prevDest = destEl ? destEl.value : values.destination;
    if (depEl) depEl.value = prevDest;
    if (destEl) destEl.value = prevDep;
    refresh(form);
  }

  function clearInterests() {
    const form = formRef.current;
    if (!form) return;
    hasInteractedRef.current = true;
    for (const input of form.querySelectorAll('input[name="interest"]')) {
      input.checked = false;
    }
    refresh(form);
  }

  function setControl(name, value) {
    hasInteractedRef.current = true;
    formRef.current.elements.namedItem(name).value = value;
    if (name === "startDate" || name === "durationDays") syncComputedEnd(formRef.current);
    refresh(formRef.current);
  }

  function updateDescriptionDraft(nextText) {
    hasInteractedRef.current = true;
    setDescriptionDraft(nextText);
    setValues(prev => ({ ...prev, additionalRequirements: nextText }));
  }

  function selectBudgetTier(tier) {
    hasInteractedRef.current = true;
    budgetTouchedRef.current = true;
    const formatted = formatBudgetInput(String(tier.amountVnd));
    const form = formRef.current;
    const input = form?.elements.namedItem("budgetAmount");
    if (input) input.value = formatted;
    prevBudgetRef.current = formatted;
    if (form) refresh(form, true);
    else setValues(prev => ({ ...prev, budgetAmount: formatted }));
  }

  // The slider writes the text field but never resizes its own range.
  function slideBudget(event) {
    budgetTouchedRef.current = true;
    setControl("budgetAmount", formatBudgetInput(event.currentTarget.value));
  }

  // Focus is applied after React commits, when the target question is no longer hidden.
  function focusStep(next, name, focusSelector) {
    setFocusRequest({ step: next, name, focusSelector });
  }

  function goToStep(next, { edit = false, name, focusSelector, returnTo } = {}) {
    hasInteractedRef.current = true;
    setReached(prev => {
      if (next <= step && step !== REVIEW && !prev.has(step)) return prev;
      const copy = new Set(prev);
      if (next > step) {
        for (let index = step; index < next; index += 1) copy.add(index);
      }
      if (step === REVIEW || next === REVIEW) copy.add(REVIEW);
      return copy;
    });
    setStep(next);
    setEditing(edit);
    if (returnTo != null) setReturnStep(returnTo);
    else if (!edit) setReturnStep(null);
    focusStep(next, name, focusSelector);
  }

  // Sends the user to the earliest question that still has a problem.
  function routeErrors(found) {
    const names = Object.keys(found).filter(name => name !== "form");
    if (!names.length) {
      setFormErrorFocus(count => count + 1);
      return;
    }
    const first = names.sort((a, b) => stepOf(a) - stepOf(b))[0];
    const target = stepOf(first);
    goToStep(target, { edit: target !== REVIEW, name: first, returnTo: target !== REVIEW ? REVIEW : undefined });
  }

  function snapBudgetField(form) {
    const input = form.elements.namedItem("budgetAmount");
    if (!input) return;
    const shown = formatBudgetInput(input.value);
    if (shown === input.value) return;
    input.value = shown;
    refresh(form);
  }

  function next() {
    const form = formRef.current;
    snapBudgetField(form);
    const all = clientErrors(new FormData(form));
    const names = fieldsOf(step);
    const found = Object.fromEntries(Object.entries(all).filter(([name]) => names.includes(name)));
    setErrors(found);
    setBad(found);
    if (Object.keys(found).length) {
      focusStep(step, names.find(name => found[name]));
      return;
    }
    if (returnStep != null) {
      const target = returnStep;
      setReturnStep(null);
      goToStep(target);
      return;
    }
    goToStep(editing || step === STYLE ? REVIEW : step + 1);
  }

  function back() {
    goToStep(Math.max(0, step - 1));
  }

  function openPicker(name) {
    const input = formRef.current.elements.namedItem(name);
    input.focus();
    try {
      // Called from the click handler, so the browser sees a user gesture.
      if (typeof input.showPicker === "function") input.showPicker();
    } catch { /* Focus is the fallback when the browser refuses the picker. */ }
  }

  function onInput(event) {
    hasInteractedRef.current = true;
    const form = event.currentTarget;
    const target = event.target;
    if (target.name === "startDate" || target.name === "durationDays") {
      syncComputedEnd(form);
    }
    if (target.name === "budgetAmount") {
      budgetTouchedRef.current = true;
      const formatted = formatLiveBudget(target.value, prevBudgetRef.current);
      if (formatted !== target.value) target.value = formatted;
    }
    if (target.name === "tripName") {
      tripNameTouchedRef.current = true;
    }
    refresh(form, target.name === "budgetAmount");
  }

  function applyExample(example) {
    hasInteractedRef.current = true;
    budgetTouchedRef.current = true;
    tripNameTouchedRef.current = false;
    const startDate = addDaysIso(localTodayIso(), example.offsetDays);
    const endDate = endDateFromLength(startDate, example.durationDays);
    const formattedBudget = formatBudgetInput(String(example.budgetAmount));
    const nextValues = {
      tripId: generateTripId(),
      tripName: "",
      departureLocation: example.departureLocation,
      destination: example.destination,
      periodType: "dates",
      startDate,
      endDate,
      durationDays: example.durationDays,
      travelMonth: localYearMonth(),
      flexibleDays: example.durationDays,
      travelerCount: example.travelerCount,
      budgetAmount: formattedBudget,
      budgetScope: example.budgetScope,
      interests: example.interests,
      tripPace: example.tripPace || DEFAULT_TRIP_PACE,
      additionalRequirements: "",
    };
    setInitialData({
      values: nextValues,
      budgetSliderValue: example.budgetAmount,
      budgetSliderMax: Math.max(BUDGET_SLIDER_MAX, example.budgetAmount),
      budgetIsSet: true,
      budgetTouched: true,
      tripNameTouched: false,
      descriptionDraft: "",
    });
    setFormSeed(nextValues);
    setValues(nextValues);
    setBudgetSliderValue(example.budgetAmount);
    setBudgetSliderMax(Math.max(BUDGET_SLIDER_MAX, example.budgetAmount));
    setBudgetIsSet(true);
    setDescriptionDraft("");
    prevBudgetRef.current = formattedBudget;
    setErrors({});
    setBad({});
    setSubmitted(false);
    setEditing(false);
    setReturnStep(null);
    setReached(new Set([PLACES, DATES, PARTY, STYLE, REVIEW]));
    setStep(REVIEW);
    setFormKey((key) => key + 1);
    focusStep(REVIEW);
  }

  function clearForm() {
    hasInteractedRef.current = false;
    budgetTouchedRef.current = false;
    tripNameTouchedRef.current = false;
    resetPipelineSession();
    try {
      window.sessionStorage?.removeItem(WIZARD_DRAFT_KEY);
      window.sessionStorage?.removeItem("tpva-travel-request");
      window.sessionStorage?.removeItem("tpva-ai-plan");
      window.sessionStorage?.removeItem("tpva-generation-id");
    } catch {}
    if (typeof window !== "undefined" && typeof window.dispatchEvent === "function") {
      window.dispatchEvent(new window.CustomEvent("tpva-trip-saved"));
    }
    const fresh = buildFreshValues();
    const initialSuggestion = computeFallbackBudgetSuggestion({
      destination: fresh.destination,
      departure: fresh.departureLocation,
      durationDays: Number(fresh.durationDays) || Number(DEFAULT_DURATION_DAYS),
      travelers: Number(fresh.travelerCount) || Number(DEFAULT_TRAVELER_COUNT),
    });
    setInitialData(null);
    setFormSeed(fresh);
    setFormKey((key) => key + 1);
    setStep(0);
    setEditing(false);
    setValues(fresh);
    setBudgetSuggestion(initialSuggestion);
    setBudgetSliderValue(initialSuggestion.recommendedAmountVnd);
    setBudgetSliderMax(Math.max(BUDGET_SLIDER_MAX, initialSuggestion.recommendedAmountVnd));
    setBudgetIsSet(true);
    prevBudgetRef.current = fresh.budgetAmount;
    setErrors({});
    setBad({});
    setSubmitted(false);
    setDescriptionDraft("");
    setReached(new Set());
    setReturnStep(null);
  }

  async function onSubmit(event) {
    event.preventDefault();
    if (step !== REVIEW) { next(); return; }
    if (sending) return;
    snapBudgetField(event.currentTarget);
    const data = new FormData(event.currentTarget);
    const found = placeErrors(clientErrors(data));
    setSubmitted(true);
    setBad(found);
    setErrors(found);
    if (Object.keys(found).length) { routeErrors(found); return; }
    setSending(true);
    try {
      const payload = buildPayload(data);
      const result = await validateTravelRequest(payload);
      hasInteractedRef.current = false;
      try {
        window.sessionStorage?.removeItem(WIZARD_DRAFT_KEY);
      } catch {}
      saveTripForResults(payload);
      onValidated?.(result?.normalized ?? result?.data ?? payload);
      setErrors({});
      setBad({});
      navigate("/results");
    } catch (error) {
      const serverErrors = placeErrors(error.status === 422
        ? hideDestinationErrors(serverFieldErrors(error.body))
        : { form: "Could not send the request." });
      if (!Object.keys(serverErrors).length) serverErrors.form = "The request is invalid.";
      setErrors(serverErrors);
      setBad(serverErrors);
      routeErrors(serverErrors);
    } finally {
      setSending(false);
    }
  }

  const described = (name, extra, base) => {
    const ids = [extra, bad[name] ? `${name}-error` : null].filter(Boolean).join(" ");
    const className = [base, bad[name] ? "invalid" : null].filter(Boolean).join(" ");
    return {
      ...(className ? { className } : {}),
      ...(bad[name] ? { "aria-invalid": true } : {}),
      ...(ids ? { "aria-describedby": ids } : {}),
    };
  };

  const { min: startMin, max: startMax } = startDateBounds();
  const dayCount = isValidTripDays(values.durationDays)
    ? Number(values.durationDays)
    : inclusiveDays(values.startDate, values.endDate);
  const computedEnd = isValidTripDays(values.durationDays) && isIsoDate(values.startDate)
    ? endDateFromLength(values.startDate, values.durationDays)
    : values.endDate;
  const when = values.startDate && computedEnd && dayCount
    ? `${showDate(values.startDate)} – ${showDate(computedEnd)} · ${days(dayCount)}`
    : "";
  const budget = values.budgetAmount ? `${formatBudgetInput(values.budgetAmount)} VND` : "";
  const progress = progressOf(step, reached.size);
  const travelers = values.travelerCount ? `${values.travelerCount} ${values.travelerCount === "1" ? "traveler" : "travelers"}` : "";
  const styleNames = INTERESTS.filter(([type]) => (values.interests ?? []).includes(type)).map(([, label]) => label);
  const styleText = styleNames.length ? styleNames.join(", ") : "Nothing selected";
  const currentPace = values.tripPace || DEFAULT_TRIP_PACE;
  const currentPaceLabel = paceLabel(currentPace);
  const hasDraft = descriptionDraft.trim() !== "";
  const review = [
    ["Leaving from", values.departureLocation?.trim(), PLACES, "departure", "#departureLocation"],
    ["Going to", values.destination?.trim() || NO_DESTINATION, PLACES, "destination", "#destination"],
    ["When", when, DATES, "dates", "#startDate"],
    ["Travelers", travelers, PARTY, "travelers", "#travelerCount"],
    ["Budget", budget, PARTY, "budget", "#budgetAmount"],
    ["Travel style", styleText, STYLE, "style", "#styleCultural"],
    ["Trip pace", currentPaceLabel, STYLE, "pace", '.request-pace-card[aria-checked="true"], input[name="tripPace"]:checked'],
  ];
  const currentBudgetNum = Number(normalizeBudgetInput(values.budgetAmount));
  const minBudgetVnd = minBudgetVndForTravelers(values.travelerCount);
  const effectiveBudgetSliderMax = Math.max(budgetSliderMax, minBudgetVnd);
  const effectiveBudgetSliderValue = Math.min(effectiveBudgetSliderMax, Math.max(minBudgetVnd, budgetSliderValue));
  const perPersonHint = formatPerPersonHint(values.budgetAmount, values.travelerCount);
  const nextLabel = returnStep === REVIEW ? "Back to review" : "Next";
  const hasTypedRoute = Boolean(values.departureLocation?.trim() || values.destination?.trim());
  const departure = values.departureLocation?.trim() || "Not added yet";
  const destination = values.destination?.trim() || "Not added yet";
  const notesPreview = hasDraft
    ? (descriptionDraft.trim().length > 46 ? `${descriptionDraft.trim().slice(0, 46)}...` : descriptionDraft.trim())
    : "";
  const styleHeadline = `${styleNames.length ? styleText : "Any style"} · ${currentPaceLabel} pace`;
  const styleAnswer = hasDraft ? (
    <span className="wizard-style-answer">
      <span className="wizard-style-answer-main">{styleHeadline}</span>
      <span className="wizard-style-answer-note">&ldquo;{notesPreview}&rdquo;</span>
    </span>
  ) : styleHeadline;
  const summaryItems = [
    {
      step: PLACES,
      question: STEP_TITLES[PLACES],
      answer: <span className="wizard-route-answer"><RouteText from={departure} to={destination} /></span>,
      livePreview: hasTypedRoute
        ? <span className="wizard-route-answer"><RouteText from={departure} to={destination} /></span>
        : null,
    },
    {
      step: DATES,
      question: STEP_TITLES[DATES],
      answer: when || "Not added yet",
    },
    {
      step: PARTY,
      question: STEP_TITLES[PARTY],
      answer: [travelers, budget].filter(Boolean).join(" · ") || "Not added yet",
    },
    {
      step: STYLE,
      question: STEP_TITLES[STYLE],
      answer: styleAnswer,
      livePreview: styleAnswer,
    },
  ];

  const question = (index, art, title, children, hint, optional = false) => (
    <section id={`request-step-${index}`} data-step={index} className="request-step request-question" hidden={step !== index} aria-labelledby={`request-step-${index}-title`}>
      <div className="request-question-heading">
        <h2 id={`request-step-${index}-title`} className="request-question-title">{title}</h2>
        <StepArt name={art} />
      </div>
      {optional ? <p className="request-optional">Optional</p> : null}
      {hint && <p className="request-question-hint" id={`request-step-${index}-hint`}>{hint}</p>}
      <div className="request-question-body">{children}</div>
    </section>
  );

  return (
    <form ref={formRef} key={formKey} className="planner compact-form simple-request-form question-form" onSubmit={onSubmit} onInput={onInput} noValidate>
      <div className="wizard-scroll-region">
        {errors.form && <p className="error" role="alert" id="request-form-error" tabIndex={-1}>{errors.form}</p>}
        <div className={`wizard-stage${step === REVIEW ? " wizard-stage--review" : ""}`}>
          <div className="wizard-main">
          {question(PLACES, "describe", STEP_TITLES[PLACES], <>
            <div className="request-route">
              <Field label="Departing from" name="departureLocation" error={errors.departureLocation} bad={bad}>
                <ProvinceInput id="departureLocation" name="departureLocation" maxLength={200} defaultValue={formSeed.departureLocation ?? ""} placeholder="e.g. Hồ Chí Minh" required data-step-focus popularHeading="Popular cities" clearLabel="Clear departing from" onPick={value => setControl("departureLocation", value)} {...described("departureLocation", null, "request-tile-input")} />
              </Field>
              <div className="request-route-swap-row">
                <button
                  type="button"
                  className="request-route-swap"
                  onClick={swapRoute}
                  aria-label="Swap departing from and destination"
                  title="Swap departing from and destination"
                >
                  <Icon name="swap" size={14} />
                  <span>Swap route</span>
                </button>
              </div>
              <Field label="Destination" name="destination" error={errors.destination} bad={bad} optional>
                <ProvinceInput id="destination" name="destination" defaultValue={formSeed.destination ?? ""} placeholder="e.g. Huế" maxLength={200} clearLabel="Clear destination" onPick={value => setControl("destination", value)} {...described("destination", "destination-hint", "request-tile-input")} />
                <p className="visually-hidden" id="destination-hint">{DESTINATION_HINT}</p>
              </Field>
            </div>
            <div className="request-examples" aria-label="Quick trip examples">
              <span className="request-examples-label">Try a sample:</span>
              <div className="request-example-pills">
                {QUICK_EXAMPLES.map((example) => (
                  <button
                    key={example.id}
                    type="button"
                    className="request-example-pill"
                    data-testid={`quick-example-${example.id}`}
                    onClick={() => applyExample(example)}
                  >
                    {exampleSummary(example)}
                  </button>
                ))}
              </div>
            </div>
          </>) }

          {question(DATES, "calendar", STEP_TITLES[DATES], <>
            <div className="request-date-grid">
              <Field label="Start date" name="startDate" error={errors.startDate} bad={bad} required className="request-span">
                <div className="request-date-control">
                  <input id="startDate" name="startDate" type="date" lang="en-GB" min={startMin} max={startMax} defaultValue={formSeed.startDate ?? ""} required data-step-focus onClick={() => openPicker("startDate")} {...described("startDate")} />
                  <button type="button" className="request-picker" aria-label="Open calendar for Start date" onClick={() => openPicker("startDate")}><CalendarIcon /></button>
                </div>
              </Field>
              <div className="field request-span">
                <span id="durationDays-label">How many days?<span className="req" aria-hidden="true">*</span></span>
                <ChoiceGroup
                  labelledBy="durationDays-label"
                  describedBy={errors.durationDays ? "durationDays-error" : undefined}
                  className="request-choices request-choices-days"
                  value={values.durationDays}
                  onChange={count => setControl("durationDays", count)}
                  options={Array.from({ length: MAX_TRIP_DAYS }, (_, index) => ({ value: String(index + 1), label: index === 0 ? "day" : "days" }))}
                />
                <input id="durationDays" name="durationDays" type="hidden" required />
                <input id="endDate" name="endDate" type="hidden" />
                <StepError name="durationDays" error={errors.durationDays} />
                <StepError name="endDate" error={errors.endDate} />
              </div>
              {isIsoDate(values.startDate) && isValidTripDays(values.durationDays) && (
                <p className="request-question-hint request-span" aria-live="polite">{formatReturnLabel(endDateFromLength(values.startDate, values.durationDays))}</p>
              )}
            </div>
          </>)}

          {question(PARTY, "travelers", STEP_TITLES[PARTY], <>
            <div className="field request-travelers-card">
              <div className="field-label-row">
                <label id="travelerCount-label" htmlFor="travelerCount">How many travelers?<span className="req" aria-hidden="true">*</span></label>
                <span className="request-section-hint">Whole number (1–{MAX_TRAVELERS})</span>
              </div>
              <input
                id="travelerCount"
                name="travelerCount"
                type="number"
                inputMode="numeric"
                min="1"
                max={MAX_TRAVELERS}
                step="1"
                defaultValue={formSeed.travelerCount ?? DEFAULT_TRAVELER_COUNT}
                onKeyDown={(event) => {
                  if ([".", ",", "e", "E", "+", "-"].includes(event.key)) {
                    event.preventDefault();
                  }
                }}
                placeholder="e.g. 2"
                required
                data-step-focus
                {...described("travelerCount", null, "request-tile-input")}
              />
              <StepError name="travelerCount" error={errors.travelerCount} />
            </div>
            <div className="simple-budget request-budget">
              <label htmlFor="budgetAmount">What is your budget?<span className="req" aria-hidden="true">*</span></label>
              <div className="budget-suggestion-box">
                <div className="budget-suggestion-head">
                  <span className="budget-suggestion-label">Suggested group budget</span>
                </div>
                <div className="budget-tier-pills" role="group" aria-label="Suggested budget tiers">
                  {(budgetSuggestion?.tiers ?? []).map((tier) => {
                    const selected = Number.isSafeInteger(currentBudgetNum) && currentBudgetNum === tier.amountVnd;
                    return (
                      <button
                        key={tier.id}
                        type="button"
                        className={`budget-tier-chip${selected ? " is-selected" : ""}`}
                        data-testid={`budget-tier-${tier.id}`}
                        aria-pressed={selected}
                        onClick={() => selectBudgetTier(tier)}
                      >
                        <strong>{tier.label}</strong>
                        <span>{formatBudgetInput(String(tier.amountVnd))} VND</span>
                      </button>
                    );
                  })}
                </div>
              </div>
              <div className="budget-amount-row">
                <input id="budgetAmount" name="budgetAmount" type="text" inputMode="numeric" defaultValue={formSeed.budgetAmount ?? ""} placeholder={`e.g. ${formatBudgetInput(String(minBudgetVnd))}`} onBlur={event => { const shown = formatBudgetInput(event.currentTarget.value); if (shown !== event.currentTarget.value) setControl("budgetAmount", shown); }} required {...described("budgetAmount", null, "request-tile-input")} />
                {perPersonHint && (
                  <p className="budget-per-person-hint" aria-live="polite">{perPersonHint}</p>
                )}
              </div>
              <StepError name="budgetAmount" error={errors.budgetAmount} />
              <input id="budgetSlider" type="range" min={minBudgetVnd} max={effectiveBudgetSliderMax} step={BUDGET_STEP_VND} value={effectiveBudgetSliderValue} onChange={slideBudget} onPointerUp={slideBudget} onKeyUp={event => { if (["Home", "End", "ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown", "PageUp", "PageDown"].includes(event.key)) slideBudget(event); }} aria-label="Budget slider (VND)" aria-valuetext={budgetIsSet ? `${formatBudgetInput(effectiveBudgetSliderValue)} VND` : "Budget not set"} aria-describedby={errors.budgetAmount ? "budgetAmount-error" : undefined} />
              <div className="budget-range-labels" aria-hidden="true"><span>{formatBudgetInput(String(minBudgetVnd))} VND</span><span>{formatBudgetInput(String(effectiveBudgetSliderMax))} VND</span></div>
              <input type="hidden" name="budgetScope" value={isSoloTravelerCount(values.travelerCount) ? "perPerson" : "group"} readOnly />
            </div>
          </>)}

          {question(STYLE, "style", STEP_TITLES[STYLE], <>
            <div className="request-pace-section">
              <div className="request-section-head">
                <span id="tripPace-label" className="request-pace-label">Trip pace</span>
                <span className="request-section-hint">Choose one</span>
              </div>
              <div
                className="request-pace-grid"
                role="radiogroup"
                aria-labelledby="tripPace-label"
                onKeyDown={(event) => {
                  const keys = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 };
                  let nextIndex;
                  if (event.key === "Home") nextIndex = 0;
                  else if (event.key === "End") nextIndex = TRIP_PACES.length - 1;
                  else if (keys[event.key] != null) {
                    const current = TRIP_PACES.findIndex((item) => item.value === currentPace);
                    const from = current < 0 ? 0 : current;
                    nextIndex = (from + keys[event.key] + TRIP_PACES.length) % TRIP_PACES.length;
                  } else return;
                  event.preventDefault();
                  setControl("tripPace", TRIP_PACES[nextIndex].value);
                  event.currentTarget.querySelectorAll('[role="radio"]')[nextIndex]?.focus();
                }}
              >
                {TRIP_PACES.map((option) => {
                  const checked = currentPace === option.value;
                  return (
                    <button
                      key={option.value}
                      type="button"
                      role="radio"
                      className="request-pace-card"
                      data-testid={`trip-pace-${option.value}`}
                      aria-checked={checked}
                      tabIndex={checked ? 0 : -1}
                      data-step-focus={checked ? true : undefined}
                      onClick={() => setControl("tripPace", option.value)}
                    >
                      <span className="request-pace-card-top">
                        <span className="choice-indicator choice-indicator--radio" aria-hidden="true" />
                        <strong>{option.label}</strong>
                      </span>
                      <small>{option.description}</small>
                    </button>
                  );
                })}
              </div>
              <input id="tripPace" name="tripPace" type="hidden" value={currentPace} readOnly />
            </div>
            <div className="request-style-section">
              <div className="request-section-head">
                <label htmlFor="tripDescription" className="request-section-label">Notes</label>
                <span className="request-section-hint">Tap a tag or write your own · Optional</span>
              </div>
              <div className={`notes-composer${bad.additionalRequirements ? " is-invalid" : ""}`}>
                <div className="notes-tag-bar" role="group" aria-label="Interests">
                  <span className="notes-tag-label">Interests:</span>
                  {INTERESTS.map(([type, label]) => {
                    const isSelected = (values.interests ?? []).includes(type);
                    return (
                      <label
                        key={type}
                        className={`notes-interest-tag${isSelected ? " is-selected" : ""}`}
                        data-testid={`interest-tag-${type}`}
                      >
                        <input
                          id={type === "culture" ? "styleCultural" : `style-${type}`}
                          className="notes-interest-input"
                          type="checkbox"
                          name="interest"
                          value={type}
                          defaultChecked={Boolean(formSeed.interests?.includes(type))}
                        />
                        {isSelected ? (
                          <span className="notes-tag-check" aria-hidden="true">&#10003;</span>
                        ) : (
                          <span className="notes-tag-prefix" aria-hidden="true">+</span>
                        )}
                        <span>{label}</span>
                        {isSelected && <span className="notes-tag-remove" aria-hidden="true">&times;</span>}
                      </label>
                    );
                  })}
                  {(values.interests ?? []).length > 0 && (
                    <button type="button" className="notes-clear-tags" onClick={clearInterests}>
                      Clear all
                    </button>
                  )}
                </div>
                <textarea
                  id="tripDescription"
                  name="additionalRequirements"
                  className="request-describe"
                  rows={4}
                  maxLength={ADDITIONAL_REQUIREMENTS_MAX}
                  value={descriptionDraft}
                  onChange={event => updateDescriptionDraft(event.target.value)}
                  placeholder={DESCRIPTION_PLACEHOLDER}
                  {...described("additionalRequirements", "request-describe-count", "request-describe")}
                />
                <div className="notes-composer-footer">
                  <p className="request-char-count" id="request-describe-count">{descriptionDraft.length} / {ADDITIONAL_REQUIREMENTS_MAX}</p>
                </div>
              </div>
              <StepError name="additionalRequirements" error={errors.additionalRequirements} />
            </div>
          </>, null, true)}

            <section id={`request-step-${REVIEW}`} data-step={REVIEW} className="request-step request-question" hidden={step !== REVIEW} aria-labelledby={`request-step-${REVIEW}-title`}>
            <div className="request-question-heading">
              <h2 id={`request-step-${REVIEW}-title`} className="request-question-title" tabIndex={-1} data-step-focus>{STEP_TITLES[REVIEW]}</h2>
              <StepArt name="review" />
            </div>
            <div className="request-question-body">
              <input type="hidden" name="tripId" value={values.tripId ?? ""} readOnly />
              <div className="review-trip-name-box">
                <label htmlFor="tripName">Trip name</label>
                <input
                  id="tripName"
                  name="tripName"
                  type="text"
                  maxLength={TRIP_NAME_MAX}
                  value={tripNameTouchedRef.current ? values.tripName : (values.tripName || defaultTripName(values))}
                  onChange={event => {
                    hasInteractedRef.current = true;
                    tripNameTouchedRef.current = true;
                    const nextVal = event.currentTarget.value;
                    setValues(prev => ({ ...prev, tripName: nextVal }));
                  }}
                  onBlur={event => {
                    const trimmed = event.currentTarget.value.trim();
                    if (!trimmed) {
                      tripNameTouchedRef.current = false;
                      setValues(prev => ({ ...prev, tripName: "" }));
                    } else if (trimmed !== event.currentTarget.value) {
                      setValues(prev => ({ ...prev, tripName: trimmed }));
                    }
                  }}
                  {...described("tripName", null, "review-trip-name-input")}
                />
                <StepError name="tripName" error={errors.tripName} />
              </div>
              <dl className="request-review">
                {review.map(([label, value, target, key, focusSelector]) => (
                  <div key={key} className={value ? undefined : "missing"}>
                    <dt>{label}</dt>
                    <dd>{value || "Not set yet"}</dd>
                    <button type="button" className="request-edit" aria-label={`Edit ${key}`} onClick={() => goToStep(target, { edit: true, returnTo: REVIEW, focusSelector })}>Edit</button>
                  </div>
                ))}
                <div className="request-review-draft">
                  <dt>Extra description</dt>
                  <dd>{hasDraft ? descriptionDraft.trim() : "Nothing added"}</dd>
                  <button type="button" className="request-edit" aria-label="Edit description" onClick={() => goToStep(STYLE, { edit: true, returnTo: REVIEW, focusSelector: "#tripDescription" })}>Edit</button>
                </div>
              </dl>
            </div>
            </section>
          </div>

          {step !== REVIEW && (
            <aside className="wizard-summary-panel" aria-label="Trip summary">
            <ol id="request-thread-list" className="request-thread wizard-thread">
              {summaryItems.map(item => {
                const isCurrent = item.step === step;
                const isReached = reached.has(item.step);
                return (
                  <li key={item.step} className={`request-thread-pair${isCurrent ? " is-current" : ""}${isReached ? " is-answered" : " is-upcoming"}`}>
                    {isReached ? (
                      <button
                        type="button"
                        className={`request-thread-item${isCurrent ? " is-current" : ""}`}
                        aria-current={isCurrent ? "step" : undefined}
                        onClick={() => { if (!isCurrent) goToStep(item.step, { edit: true, returnTo: step }); }}
                        aria-label={`Edit answer: ${item.question}`}
                      >
                        <span className="request-thread-q">
                          <span>{item.question}</span>
                          {isCurrent && <span className="wizard-chat-current-pill" aria-hidden="true">Current</span>}
                        </span>
                        <span className="request-thread-a">
                          <span className="request-thread-a-text">{item.answer}</span>
                          <span className="request-thread-edit" aria-hidden="true">
                            <svg viewBox="0 0 24 24" width="12" height="12" focusable="false">
                              <path fill="currentColor" d="M3 17.25V21h3.75L17.81 9.94l-3.75-3.75L3 17.25zm17.71-10.21a1 1 0 0 0 0-1.41l-2.34-2.34a1 1 0 0 0-1.41 0l-1.83 1.83 3.75 3.75 1.83-1.83z" />
                            </svg>
                          </span>
                        </span>
                      </button>
                    ) : (
                      <div
                        className={`wizard-thread-bubble-pair ${isCurrent ? "is-active" : "is-upcoming"}`}
                        aria-current={isCurrent ? "step" : undefined}
                      >
                        <span className="request-thread-q">
                          <span>{item.question}</span>
                          {isCurrent && <span className="wizard-chat-current-pill" aria-hidden="true">Current</span>}
                        </span>
                        <span className={`request-thread-a${isCurrent && item.livePreview ? "" : " is-pending"}`}>
                          <span className="request-thread-a-text">
                            {isCurrent && item.livePreview ? item.livePreview : "Not added yet"}
                          </span>
                        </span>
                      </div>
                    )}
                  </li>
                );
              })}
            </ol>
            <p className="wizard-summary-note">Your answers appear here so you can review and edit them.</p>
            </aside>
          )}
        </div>
        <div className="request-progress">
          <div className="request-progress-meta">
            <strong>Form completion</strong>
            <p className="completion-label" aria-live="polite">{progress}% complete</p>
          </div>
          <BusIllustration progress={progress} />
        </div>
      </div>

      <div className="actions request-actions">
        <div className="request-footer">
          <div className="request-footer-left">
            {step > 0 && (
              <button className="request-back" type="button" onClick={back}>
                <span aria-hidden="true">‹</span> Back
              </button>
            )}
          </div>
          <div className="request-footer-center">
            <button className="request-link" type="button" onClick={clearForm}>Clear form</button>
          </div>
          <div className="request-footer-right">
            <button className="primary request-next" type="submit" disabled={sending}>
              {step === REVIEW ? (sending ? "Creating plans…" : "Create itinerary") : (
                <>
                  {nextLabel}
                  <Icon name="arrowRight" size={15} className="request-next-arrow" />
                </>
              )}
            </button>
          </div>
        </div>
      </div>
    </form>
  );
}
