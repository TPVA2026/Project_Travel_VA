import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import Icon from "../common/Icon.jsx";
import { BusIllustration } from "../common/Illustrations.jsx";
import ProvinceInput from "./ProvinceInput.jsx";
import { saveTripForResults, validateTravelRequest } from "../../services/api";
import { buildPayload, clientErrors, serverFieldErrors, valueErrors, progressOf, formatBudgetInput, normalizeBudgetInput, inclusiveDays, isSoloTravelerCount, ADDITIONAL_REQUIREMENTS_MAX, MAX_TRIP_DAYS, MAX_TRAVELERS, tripLimitHint, startDateBounds, isValidTripDays, endDateFromLength, formatReturnLabel, formatBangkokDate, isIsoDate, MIN_BUDGET_VND, INTERESTS, TRIP_PACES, DEFAULT_TRIP_PACE, paceLabel, extractPaceFromRequirements, localTodayIso, addDaysIso } from "./travelRequest";

// The slider's standard range is 1,000,000..80,000,000 VND. It is not a limit on valid budget
// input: a larger exact amount typed by hand widens the range so the slider can show it.
export const BUDGET_SLIDER_MAX = 80_000_000;
const WIZARD_DRAFT_KEY = "tpva-wizard-draft";
const PLACES = 0;
const DATES = 1;
const PARTY = 2;
const STYLE = 3;
const DESCRIBE = 4;
const REVIEW = 5;
const TRAVELER_OPTIONS = [
  { value: "1", label: "traveler" },
  { value: "2", label: "travelers" },
  { value: "3", label: "travelers" },
  { value: "4+", label: "group" },
];
const DESCRIPTION_PLACEHOLDER = [
  "For example:",
  "We love seafood but would rather avoid spicy food.",
  "We prefer taxis and short walks over motorbikes.",
  "We enjoy culture, nature and slow mornings.",
  "One of us is an older adult, so an easy pace helps.",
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
  additionalRequirements: DESCRIBE,
};
const QUICK_EXAMPLES = [
  {
    id: "danang-2d",
    label: "Đà Nẵng · 2 days · 5M VND",
    departureLocation: "Hồ Chí Minh",
    destination: "Đà Nẵng",
    offsetDays: 7,
    durationDays: "2",
    travelerCount: "2",
    budgetAmount: 5_000_000,
    budgetScope: "group",
    interests: ["sightseeing", "relaxation"],
    tripPace: "balanced",
  },
  {
    id: "hue-3d",
    label: "Huế · 3 days · 6M VND",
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
// Shown on review when the destination is skipped; destinations are suggested downstream.
export const NO_DESTINATION = "Not chosen. We'll suggest destinations based on your trip.";
export const DESTINATION_HINT = "Skip it and we'll suggest destinations based on your trip.";
// One short request-level message when the server cannot plan the typed destination.
export const DESTINATION_UNAVAILABLE = "We couldn't plan a trip to that destination. Edit it or skip it to get suggestions.";
const CONTROL_NAME = { interests: "interest" };

function buildFreshValues() {
  return {
    departureLocation: "",
    destination: "",
    startDate: "",
    endDate: "",
    durationDays: "",
    travelerCount: "",
    budgetAmount: "",
    budgetScope: "group",
    interests: [],
    tripPace: DEFAULT_TRIP_PACE,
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
  const snapped = validAmount ? Math.max(MIN_BUDGET_VND, Math.floor(amountNum / 1_000_000) * 1_000_000) : MIN_BUDGET_VND;
  const { pace, cleanedText } = extractPaceFromRequirements(saved.additionalRequirements);
  return {
    values: {
      departureLocation: String(saved.departureLocation ?? ""),
      destination: String(saved.preferences?.destination ?? ""),
      startDate: String(saved.travelPeriod?.startDate ?? ""),
      endDate: String(saved.travelPeriod?.endDate ?? ""),
      durationDays: saved.durationDays != null ? String(saved.durationDays) : "",
      travelerCount: countStr,
      budgetAmount: validAmount ? formatBudgetInput(String(amountNum)) : "",
      budgetScope: isSoloTravelerCount(countStr) ? "perPerson" : "group",
      interests: Array.isArray(saved.preferences?.interests)
        ? saved.preferences.interests.map(item => item?.type).filter(Boolean)
        : [],
      tripPace: pace,
    },
    budgetSliderValue: snapped,
    budgetSliderMax: Math.max(BUDGET_SLIDER_MAX, amountNum),
    budgetIsSet: validAmount,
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
        departureLocation: String(parsed.values.departureLocation ?? ""),
        destination: String(parsed.values.destination ?? ""),
        startDate: String(parsed.values.startDate ?? ""),
        endDate: String(parsed.values.endDate ?? ""),
        durationDays: String(parsed.values.durationDays ?? ""),
        travelerCount: String(parsed.values.travelerCount ?? ""),
        budgetAmount: String(parsed.values.budgetAmount ?? ""),
        budgetScope: String(parsed.values.budgetScope ?? "group"),
        interests: Array.isArray(parsed.values.interests) ? parsed.values.interests.map(String) : [],
        tripPace: String(parsed.values.tripPace ?? DEFAULT_TRIP_PACE),
      },
      budgetSliderValue: Number.isFinite(Number(parsed.budgetSliderValue)) ? Number(parsed.budgetSliderValue) : MIN_BUDGET_VND,
      budgetSliderMax: Number.isFinite(Number(parsed.budgetSliderMax)) ? Math.max(BUDGET_SLIDER_MAX, Number(parsed.budgetSliderMax)) : BUDGET_SLIDER_MAX,
      budgetIsSet: Boolean(parsed.budgetIsSet),
      descriptionDraft: String(parsed.descriptionDraft ?? ""),
      reached,
    };
  } catch {
    return null;
  }
}

export default function TravelForm() {
  const navigate = useNavigate();
  const formRef = useRef(null);
  const [initialData, setInitialData] = useState(() => readWizardDraft() ?? hydrateFromSaved(readSavedTripRequest()));
  const [formSeed, setFormSeed] = useState(() => initialData?.values ?? buildFreshValues());
  const [step, setStep] = useState(() => (initialData?.fromDraft ? initialData.step : (initialData ? REVIEW : 0)));
  const [editing, setEditing] = useState(false);
  const [values, setValues] = useState(() => initialData?.values ?? formSeed);
  const [budgetSliderValue, setBudgetSliderValue] = useState(() => initialData?.budgetSliderValue ?? MIN_BUDGET_VND);
  const [budgetSliderMax, setBudgetSliderMax] = useState(() => initialData?.budgetSliderMax ?? BUDGET_SLIDER_MAX);
  const [budgetIsSet, setBudgetIsSet] = useState(() => initialData?.budgetIsSet ?? false);
  const [formKey, setFormKey] = useState(0);
  const [errors, setErrors] = useState({});
  const [bad, setBad] = useState({});
  const [submitted, setSubmitted] = useState(false);
  const [sending, setSending] = useState(false);
  const [descriptionDraft, setDescriptionDraft] = useState(() => initialData?.descriptionDraft ?? "");
  const [reached, setReached] = useState(() => (
    initialData?.fromDraft
      ? new Set(initialData.reached)
      : (initialData ? new Set([PLACES, DATES, PARTY, STYLE, DESCRIBE, REVIEW]) : new Set())
  ));
  const [returnStep, setReturnStep] = useState(null);
  const [formErrorFocus, setFormErrorFocus] = useState(0);
  const [focusRequest, setFocusRequest] = useState(null);
  const [groupExpanded, setGroupExpanded] = useState(() => Number(initialData?.values?.travelerCount ?? "") >= 4);
  const hasInteractedRef = useRef(Boolean(initialData?.fromDraft));
  const prevBudgetRef = useRef(initialData?.values?.budgetAmount ?? "");

  // Runs after the alert renders, so a request-level error is announced and focusable.
  useEffect(() => {
    if (formErrorFocus > 0) formRef.current?.querySelector("#request-form-error")?.focus();
  }, [formErrorFocus]);

  useEffect(() => {
    if (!focusRequest) return undefined;
    const section = formRef.current?.querySelector(`[data-step="${focusRequest.step}"]`);
    const wanted = focusRequest.name ? CONTROL_NAME[focusRequest.name] ?? focusRequest.name : null;
    const control = wanted && [...(section?.querySelectorAll(`[data-error-for="${wanted}"], [name="${wanted}"]`) ?? [])].find(node => node.type !== "hidden" && !node.disabled);
    (control || section?.querySelector("[data-step-focus]:not([disabled])"))?.focus({ preventScroll: true });

    const adjustScroll = () => {
      const scrollTarget = formRef.current?.querySelector(".request-topbar") || formRef.current?.closest(".plan-panel") || section || formRef.current;
      if (typeof scrollTarget?.scrollIntoView !== "function") return;
      const rect = scrollTarget.getBoundingClientRect?.();
      const isMobile = typeof window !== "undefined" && Boolean(window.matchMedia?.("(max-width: 1040px)")?.matches);
      const clearance = isMobile ? 76 : 84;
      const viewportHeight = typeof window !== "undefined" ? (window.innerHeight || 0) : 0;
      const reduced = typeof window !== "undefined" && Boolean(window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches);
      if (isMobile || !rect || rect.top < clearance || (viewportHeight > 0 && rect.top > viewportHeight * 0.45)) {
        scrollTarget.scrollIntoView({ block: "start", behavior: reduced ? "auto" : "smooth" });
      } else {
        scrollTarget.scrollIntoView({ block: "nearest" });
      }
    };

    if (typeof requestAnimationFrame === "function") {
      const frame = requestAnimationFrame(adjustScroll);
      return () => {
        if (typeof cancelAnimationFrame === "function") cancelAnimationFrame(frame);
      };
    }
    adjustScroll();
    return undefined;
  }, [focusRequest]);

  useEffect(() => {
    if (formKey > 0 && step === PLACES) formRef.current?.querySelector("#departureLocation")?.focus({ preventScroll: true });
  }, [formKey, step]);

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
          descriptionDraft,
          reached: [...reached],
        })
      );
    } catch {}
  }, [step, values, budgetSliderValue, budgetSliderMax, budgetIsSet, descriptionDraft, reached]);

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
    setValues({
      ...Object.fromEntries(["departureLocation", "destination", "startDate", "endDate", "durationDays", "travelerCount", "budgetAmount", "budgetScope", "tripPace"].map(name => [name, String(data.get(name) ?? "")])),
      interests: data.getAll("interest"),
    });
    const amount = normalizeBudgetInput(data.get("budgetAmount"));
    const validBudget = /^\d+$/.test(amount) && Number.isSafeInteger(Number(amount));
    setBudgetIsSet(validBudget);
    if (validBudget || amount === "") {
      const snapped = validBudget ? Math.floor(Number(amount) / 1_000_000) * 1_000_000 : MIN_BUDGET_VND;
      setBudgetSliderValue(Math.max(MIN_BUDGET_VND, snapped));
    }
    if (resizeBudgetRange) setBudgetSliderMax(Math.max(BUDGET_SLIDER_MAX, validBudget ? Number(amount) : 0));
  }

  function syncComputedEnd(form) {
    const start = form.elements.namedItem("startDate")?.value;
    const length = form.elements.namedItem("durationDays")?.value;
    const endInput = form.elements.namedItem("endDate");
    if (!endInput) return;
    endInput.value = endDateFromLength(start, length);
  }

  function setControl(name, value) {
    hasInteractedRef.current = true;
    formRef.current.elements.namedItem(name).value = value;
    if (name === "startDate" || name === "durationDays") syncComputedEnd(formRef.current);
    refresh(formRef.current);
  }

  function selectTravelerOption(optionValue) {
    hasInteractedRef.current = true;
    const form = formRef.current;
    if (optionValue === "4+") {
      const nextCount = Number(values.travelerCount) >= 4 ? String(values.travelerCount) : "4";
      const wasSolo = isSoloTravelerCount(values.travelerCount);
      setGroupExpanded(true);
      const currentEl = form?.elements.namedItem("travelerCount");
      if (currentEl) currentEl.value = nextCount;
      if (form) {
        const scopeEl = form.elements.namedItem("budgetScope");
        if (scopeEl && (wasSolo || scopeEl.dataset.forced === "solo" || scopeEl.value !== "perPerson")) {
          scopeEl.value = "group";
          delete scopeEl.dataset.forced;
        }
      }
      setValues(prev => ({
        ...prev,
        travelerCount: nextCount,
        budgetScope: wasSolo ? "group" : (prev.budgetScope === "perPerson" ? "perPerson" : "group"),
      }));
      setErrors(({ travelerCount: _t, ...rest }) => rest);
      setBad(({ travelerCount: _t, ...rest }) => rest);
      return;
    }
    setGroupExpanded(false);
    const currentEl = form?.elements.namedItem("travelerCount");
    if (currentEl) currentEl.value = optionValue;
    setValues(prev => ({ ...prev, travelerCount: optionValue }));
    if (form) refresh(form);
  }

  function updateDescriptionDraft(nextText) {
    hasInteractedRef.current = true;
    setDescriptionDraft(nextText);
  }

  // The slider writes the text field but never resizes its own range.
  function slideBudget(event) {
    setControl("budgetAmount", formatBudgetInput(event.currentTarget.value));
  }

  // Focus is applied after React commits, when the target question is no longer hidden.
  function focusStep(next, name) {
    setFocusRequest({ step: next, name });
  }

  function goToStep(next, { edit = false, name, returnTo } = {}) {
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
    focusStep(next, name);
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
    goToStep(editing || step === DESCRIBE ? REVIEW : step + 1);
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
      const formatted = formatLiveBudget(target.value, prevBudgetRef.current);
      if (formatted !== target.value) target.value = formatted;
    }
    refresh(form, target.name === "budgetAmount");
  }

  function applyExample(example) {
    hasInteractedRef.current = true;
    const startDate = addDaysIso(localTodayIso(), example.offsetDays);
    const endDate = endDateFromLength(startDate, example.durationDays);
    const formattedBudget = formatBudgetInput(String(example.budgetAmount));
    const nextValues = {
      departureLocation: example.departureLocation,
      destination: example.destination,
      startDate,
      endDate,
      durationDays: example.durationDays,
      travelerCount: example.travelerCount,
      budgetAmount: formattedBudget,
      budgetScope: example.budgetScope,
      interests: example.interests,
      tripPace: example.tripPace || DEFAULT_TRIP_PACE,
    };
    setInitialData({
      values: nextValues,
      budgetSliderValue: example.budgetAmount,
      budgetSliderMax: Math.max(BUDGET_SLIDER_MAX, example.budgetAmount),
      budgetIsSet: true,
      descriptionDraft: "",
    });
    setFormSeed(nextValues);
    setValues(nextValues);
    setBudgetSliderValue(example.budgetAmount);
    setBudgetSliderMax(Math.max(BUDGET_SLIDER_MAX, example.budgetAmount));
    setBudgetIsSet(true);
    setDescriptionDraft("");
    setGroupExpanded(Number(example.travelerCount) >= 4);
    prevBudgetRef.current = formattedBudget;
    setErrors({});
    setBad({});
    setSubmitted(false);
    setEditing(false);
    setReturnStep(null);
    setReached(new Set([PLACES, DATES, PARTY, STYLE, DESCRIBE, REVIEW]));
    setStep(REVIEW);
    setFormKey((key) => key + 1);
    focusStep(REVIEW);
  }

  function clearForm() {
    hasInteractedRef.current = false;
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
    setInitialData(null);
    setFormSeed(fresh);
    setFormKey((key) => key + 1);
    setStep(0);
    setEditing(false);
    setValues(fresh);
    setBudgetSliderValue(MIN_BUDGET_VND);
    setBudgetSliderMax(BUDGET_SLIDER_MAX);
    setBudgetIsSet(false);
    setGroupExpanded(false);
    prevBudgetRef.current = "";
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
      await validateTravelRequest(payload);
      hasInteractedRef.current = false;
      try {
        window.sessionStorage?.removeItem(WIZARD_DRAFT_KEY);
      } catch {}
      saveTripForResults(payload);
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
  const styleSummaryText = styleNames.length
    ? `${styleText} · ${currentPaceLabel} pace`
    : `${currentPaceLabel} pace`;
  const review = [
    ["Leaving from", values.departureLocation?.trim(), PLACES, "departure"],
    ["Going to", values.destination?.trim() || NO_DESTINATION, PLACES, "destination"],
    ["When", when, DATES, "dates"],
    ["Travelers", travelers, PARTY, "travelers"],
    ["Budget", budget, PARTY, "budget"],
    ["Travel style", styleText, STYLE, "style"],
    ["Trip pace", currentPaceLabel, STYLE, "pace"],
  ];
  const showGroupTravelerInput = groupExpanded || Number(values.travelerCount) >= 4;
  const travelerChoiceValue = showGroupTravelerInput
    ? "4+"
    : (["1", "2", "3"].includes(values.travelerCount) ? values.travelerCount : "");
  const hasDraft = descriptionDraft.trim() !== "";
  const nextLabel = returnStep === REVIEW ? "Back to review" : "Next";
  const departure = values.departureLocation?.trim() || "";
  const destination = values.destination?.trim() || NO_DESTINATION;
  const summaryItems = [
    { step: PLACES, question: "Where are you traveling?", answer: <RouteText from={departure} to={destination} />, summary: `${departure} to ${destination}` },
    { step: DATES, question: "When are you going?", answer: when },
    { step: PARTY, question: "Who is going, and what's the budget?", answer: [travelers, budget].filter(Boolean).join(" · ") },
    { step: STYLE, question: "What kind of trip should we prioritize?", answer: styleSummaryText },
    { step: DESCRIBE, question: "Is there anything else you’d like to describe?", answer: hasDraft ? descriptionDraft.trim() : "Nothing added" },
  ];

  const question = (index, art, title, children, hint, optional = false) => (
    <section id={`request-step-${index}`} data-step={index} className="request-step request-question" hidden={step !== index} aria-labelledby={`request-step-${index}-title`}>
      <StepArt name={art} />
      {optional ? <p className="request-optional">Optional</p> : null}
      <h2 id={`request-step-${index}-title`} className="request-question-title">{title}</h2>
      {hint && <p className="request-question-hint" id={`request-step-${index}-hint`}>{hint}</p>}
      <div className="request-question-body">{children}</div>
    </section>
  );

  return (
    <form ref={formRef} key={formKey} className="planner compact-form simple-request-form question-form" onSubmit={onSubmit} onInput={onInput} noValidate>
      <div className="wizard-stage">
        <div className="wizard-main">
          {step > 0 && (
            <div className="request-topbar">
              <button className="request-back" type="button" onClick={back}><span aria-hidden="true">‹</span> Back</button>
            </div>
          )}

          {question(PLACES, "describe", "Where are you traveling?", <>
            <div className="request-route">
              <Field label="Departing from" name="departureLocation" error={errors.departureLocation} bad={bad}>
                <ProvinceInput id="departureLocation" name="departureLocation" maxLength={200} defaultValue={formSeed.departureLocation ?? ""} placeholder="e.g. Hồ Chí Minh" required data-step-focus popularHeading="Popular cities" clearLabel="Clear departing from" onPick={value => setControl("departureLocation", value)} {...described("departureLocation", null, "request-tile-input")} />
              </Field>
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
                    {example.label}
                  </button>
                ))}
              </div>
            </div>
          </>, "Tell us where you're starting from and where you'd like to go.")}

          {question(DATES, "calendar", "When are you going?", <>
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
          </>, tripLimitHint())}

          {question(PARTY, "travelers", "Who is going, and what's the budget?", <>
            <div className="field">
              <label id="travelerCount-label" htmlFor="travelerCount">How many travelers?<span className="req" aria-hidden="true">*</span></label>
              <ChoiceGroup
                labelledBy="travelerCount-label"
                className="request-choices"
                value={travelerChoiceValue}
                onChange={selectTravelerOption}
                focusFirst
                options={TRAVELER_OPTIONS}
              />
              {showGroupTravelerInput ? (
                <input
                  key="traveler-group-input"
                  id="travelerCount"
                  name="travelerCount"
                  type="number"
                  min="4"
                  max={MAX_TRAVELERS}
                  step="1"
                  value={values.travelerCount ?? ""}
                  onChange={() => {}}
                  placeholder="Enter group size (4+)"
                  required
                  {...described("travelerCount", null, "request-tile-input")}
                />
              ) : (
                <input
                  key="traveler-hidden-input"
                  id="travelerCount"
                  name="travelerCount"
                  type="hidden"
                  value={values.travelerCount ?? ""}
                  readOnly
                />
              )}
              <StepError name="travelerCount" error={errors.travelerCount} />
            </div>
            <div className="simple-budget request-budget">
              <label htmlFor="budgetAmount">What is your budget?<span className="req" aria-hidden="true">*</span></label>
              <input id="budgetAmount" name="budgetAmount" type="text" inputMode="numeric" defaultValue={formSeed.budgetAmount ?? ""} placeholder="e.g. 5,000,000" onBlur={event => { const shown = formatBudgetInput(event.currentTarget.value); if (shown !== event.currentTarget.value) setControl("budgetAmount", shown); }} required data-step-focus {...described("budgetAmount", null, "request-tile-input")} />
              <StepError name="budgetAmount" error={errors.budgetAmount} />
              <input id="budgetSlider" type="range" min={MIN_BUDGET_VND} max={budgetSliderMax} step="1000000" value={budgetSliderValue} onChange={slideBudget} onPointerUp={slideBudget} onKeyUp={event => { if (["Home", "End", "ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown", "PageUp", "PageDown"].includes(event.key)) slideBudget(event); }} aria-label="Budget slider (VND)" aria-valuetext={budgetIsSet ? `${formatBudgetInput(budgetSliderValue)} VND` : "Budget not set"} aria-describedby={errors.budgetAmount ? "budgetAmount-error" : undefined} />
              <div className="budget-range-labels" aria-hidden="true"><span>{formatBudgetInput(MIN_BUDGET_VND)} VND</span><span>{formatBudgetInput(budgetSliderMax)} VND</span></div>
              <input type="hidden" name="budgetScope" value={isSoloTravelerCount(values.travelerCount) ? "perPerson" : "group"} readOnly />
            </div>
          </>)}

          {question(STYLE, "style", "What kind of trip should we prioritize?", <>
            <div className="request-style-section">
              <div className="request-section-head">
                <span className="request-section-label">Interests</span>
                <span className="request-section-hint">Select all that apply · Optional</span>
              </div>
              <div className="request-choices request-choices-style" role="group" aria-labelledby={`request-step-${STYLE}-title`}>
                {INTERESTS.map(([type, label], index) => (
                  <label key={type} className="request-choice-check">
                    <input type="checkbox" name="interest" value={type} defaultChecked={Boolean(formSeed.interests?.includes(type))} data-step-focus={index === 0 ? true : undefined} />
                    <span className="choice-indicator choice-indicator--check" aria-hidden="true">
                      <svg viewBox="0 0 12 12" width="12" height="12" focusable="false">
                        <path d="M2.2 6.2 4.8 8.8 9.8 3.4" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
                      </svg>
                    </span>
                    <span>{label}</span>
                  </label>
                ))}
              </div>
            </div>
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
          </>, "Choose any interests that fit and set your preferred daily pace.", true)}

          {question(DESCRIBE, "describe", <label htmlFor="tripDescription">Is there anything else you’d like to describe?</label>, <>
            <textarea id="tripDescription" name="additionalRequirements" className="request-describe" rows="7" maxLength={ADDITIONAL_REQUIREMENTS_MAX} value={descriptionDraft} onChange={event => updateDescriptionDraft(event.target.value)} placeholder={DESCRIPTION_PLACEHOLDER} data-step-focus {...described("additionalRequirements", `request-step-${DESCRIBE}-hint request-describe-count`, "request-describe")} />
            <p className="request-char-count" id="request-describe-count">{descriptionDraft.length}/{ADDITIONAL_REQUIREMENTS_MAX}</p>
            <StepError name="additionalRequirements" error={errors.additionalRequirements} />
          </>, "Food, transport, interests, your group or travel limits.", true)}

          <section id={`request-step-${REVIEW}`} data-step={REVIEW} className="request-step request-question" hidden={step !== REVIEW} aria-labelledby={`request-step-${REVIEW}-title`}>
            <StepArt name="review" />
            <h2 id={`request-step-${REVIEW}-title`} className="request-question-title" tabIndex={-1} data-step-focus>Your trip, ready to review.</h2>
            <div className="request-question-body">
              <dl className="request-review">
                {review.map(([label, value, target, key]) => (
                  <div key={key} className={value ? undefined : "missing"}>
                    <dt>{label}</dt>
                    <dd>{value || "Not set yet"}</dd>
                    <button type="button" className="request-edit" aria-label={`Edit ${key}`} onClick={() => goToStep(target, { edit: true, returnTo: REVIEW })}>Edit</button>
                  </div>
                ))}
                <div className="request-review-draft">
                  <dt>Extra description</dt>
                  <dd>{hasDraft ? descriptionDraft.trim() : "Nothing added"}</dd>
                  <button type="button" className="request-edit" aria-label="Edit description" onClick={() => goToStep(DESCRIBE, { edit: true, returnTo: REVIEW })}>Edit</button>
                </div>
              </dl>
            </div>
          </section>
        </div>

        <aside className="wizard-summary-panel" aria-label="Trip summary">
          <ol id="request-thread-list" className="request-thread wizard-thread">
            {summaryItems.map(item => {
              const isCurrent = item.step === step;
              const isReached = reached.has(item.step);
              return (
                <li key={item.step} className={`request-thread-pair${isCurrent ? " is-current" : ""}`}>
                  {isReached ? (
                    <button
                      type="button"
                      className={`request-thread-item${isCurrent ? " is-current" : ""}`}
                      aria-current={isCurrent ? "step" : undefined}
                      onClick={() => { if (!isCurrent) goToStep(item.step, { edit: true, returnTo: step }); }}
                      aria-label={`Edit answer: ${item.question}`}
                    >
                      <span className="request-thread-q">{item.question}</span>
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
                      className={`wizard-thread-bubble ${isCurrent ? "is-active" : "is-upcoming"}`}
                      aria-current={isCurrent ? "step" : undefined}
                    >
                      {item.question}
                    </div>
                  )}
                </li>
              );
            })}
          </ol>
          <p className="wizard-summary-note">Your answers appear here so you can review and edit them.</p>
        </aside>
      </div>

      <div className="actions request-actions">
        {errors.form && <p className="error" role="alert" id="request-form-error" tabIndex={-1}>{errors.form}</p>}
        <BusIllustration progress={progress} />
        <div className="request-footer">
          <button className="request-link" type="button" onClick={clearForm}>Clear form</button>
          <div className="request-footer-right">
            <p className="completion-label" aria-live="polite">{progress}% complete</p>
            {(step === STYLE || step === DESCRIBE) && (
              <button
                type="button"
                className="request-skip-optional"
                onClick={() => goToStep(returnStep ?? step + 1)}
              >
                Skip optional →
              </button>
            )}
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
