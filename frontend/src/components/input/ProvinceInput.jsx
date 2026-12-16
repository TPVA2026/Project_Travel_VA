import { useRef, useState } from "react";
import Icon from "../common/Icon.jsx";
import { allProvincesSorted, foldText, matchProvinces, POPULAR_PROVINCES, provinceHint } from "./provinces";

// Accessible combobox (ARIA 1.2 list autocomplete) over the 11 supported Vietnam provinces.
// The browse panel opens on a user click, on typing, or on ArrowDown / Alt+ArrowDown —
// not on programmatic or step autofocus. The text is never replaced unless the user
// picks an option; Enter without a highlighted option keeps its normal meaning
// (go to the next question).
export default function ProvinceInput({ id, onPick, className, popularHeading = "Popular destinations", clearLabel, "aria-describedby": describedBy, ...inputProps }) {
  const inputRef = useRef(null);
  const [query, setQuery] = useState(() => String(inputProps.defaultValue ?? ""));
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(-1);
  const placeAbove = false;
  const listId = `${id}-suggestions`;
  const resolvedClearLabel = clearLabel
    || (id === "departureLocation" ? "Clear departing from" : id === "destination" ? "Clear destination" : "Clear field");
  const browsing = !foldText(query);
  const matches = browsing ? [] : matchProvinces(query);
  const options = browsing
    ? [
        ...POPULAR_PROVINCES.map(name => ({ name, group: "popular", hint: provinceHint(name) })),
        ...allProvincesSorted().map(name => ({ name, group: "all", hint: provinceHint(name) })),
      ]
    : matches.map(name => ({ name, group: "match", hint: provinceHint(name) }));
  const noMatch = open && !browsing && options.length === 0;
  const shown = (open && options.length > 0) || noMatch;

  function pick(name) {
    onPick(name);
    setQuery(name);
    setOpen(false);
    setActive(-1);
  }

  function clearInput() {
    if (inputRef.current) inputRef.current.value = "";
    setQuery("");
    setOpen(false);
    setActive(-1);
    onPick("");
    inputRef.current?.focus();
  }

  function openPanel() {
    setOpen(true);
  }

  function onKeyDown(event) {
    const arrowDown = event.key === "ArrowDown";
    const arrowUp = event.key === "ArrowUp";
    if (arrowDown || (arrowUp && shown)) {
      if (!browsing && !matches.length) return;
      event.preventDefault();
      const step = arrowDown ? 1 : -1;
      openPanel();
      setActive(current => {
        if (!shown) return step > 0 ? 0 : options.length - 1;
        const next = current + step;
        return next >= options.length ? 0 : next < 0 ? options.length - 1 : next;
      });
    } else if (event.key === "Enter" && shown && active >= 0 && active < options.length) {
      event.preventDefault();
      pick(options[active].name);
    } else if (event.key === "Escape" && shown) {
      event.preventDefault();
      setOpen(false);
      setActive(-1);
    }
  }

  function renderOption(option, index) {
    return (
      <li
        key={`${option.group}-${option.name}`}
        id={`${listId}-${index}`}
        role="option"
        data-group={option.group}
        aria-selected={index === active}
        className={`request-city-option${index === active ? " active" : ""}`}
        onMouseDown={event => event.preventDefault()}
        onClick={() => pick(option.name)}
      >
        <Icon name="mapPin" size={18} className="request-city-pin" />
        <span className="request-city-text">
          <span className="request-city-name">{option.name}</span>
          <span className="request-city-hint">{option.hint}</span>
        </span>
      </li>
    );
  }

  const popular = options.map((option, index) => ({ option, index })).filter(item => item.option.group === "popular");
  const all = options.map((option, index) => ({ option, index })).filter(item => item.option.group === "all");

  return (
    <div className="request-combobox">
      <input
        ref={inputRef}
        id={id}
        {...inputProps}
        className={className}
        type="text"
        role="combobox"
        autoComplete="off"
        aria-autocomplete="list"
        aria-expanded={shown}
        aria-controls={listId}
        aria-activedescendant={shown && active >= 0 && active < options.length ? `${listId}-${active}` : undefined}
        aria-describedby={describedBy}
        onInput={event => { setQuery(event.currentTarget.value); openPanel(); setActive(-1); }}
        onFocus={event => { setQuery(event.currentTarget.value); }}
        onPointerDown={openPanel}
        onClick={openPanel}
        onKeyDown={onKeyDown}
        onBlur={() => { setOpen(false); setActive(-1); }}
      />
      {query !== "" && (
        <button
          type="button"
          className="request-combobox-clear"
          aria-label={resolvedClearLabel}
          onMouseDown={event => event.preventDefault()}
          onClick={clearInput}
        >
          ×
        </button>
      )}
      <div id={listId} className={`request-city-panel${placeAbove ? " request-city-panel--above" : ""}`} role={noMatch ? undefined : "listbox"} aria-label="Province suggestions" hidden={!shown}>
        {noMatch ? (
          <p className="request-city-empty" role="status">No matching cities — you can keep what you typed.</p>
        ) : browsing && shown ? (
          <>
            <div className="request-city-group" role="group" aria-labelledby={`${listId}-popular`} data-section="popular">
              <h3 id={`${listId}-popular`} className="request-city-heading">{popularHeading}</h3>
              <ul className="request-city-list">{popular.map(({ option, index }) => renderOption(option, index))}</ul>
            </div>
            <div className="request-city-group" role="group" aria-labelledby={`${listId}-all`} data-section="all">
              <h3 id={`${listId}-all`} className="request-city-heading">All provinces &amp; cities</h3>
              <ul className="request-city-list">{all.map(({ option, index }) => renderOption(option, index))}</ul>
            </div>
          </>
        ) : (
          shown && <ul className="request-city-list">{options.map((option, index) => renderOption(option, index))}</ul>
        )}
      </div>
    </div>
  );
}
