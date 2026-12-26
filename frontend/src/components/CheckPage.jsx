import { useEffect, useRef, useState } from "react";
import {
  ChevronDown,
  ChevronUp,
  Loader2,
  Plus,
  Printer,
  Search,
  X,
} from "lucide-react";
import { checkInteractions, searchMedicines } from "../api/client";
import {
  AUTO_GENERATED_WARNING,
  DDINTER_ATTRIBUTION,
  RECORDED_PAIR_GENERIC_LINE,
  SEVERITY_TEXTS,
  UNKNOWN_PAIR_TEXT,
  formatNotRecordedCount,
  formatPlainWordsLead,
  formatRoughGuessText,
} from "../content/copy";
import { SeverityBadge } from "./Badge";
import PrescriptionUpload from "./PrescriptionUpload";

const PRESETS = [
  {
    label: "Augmentin 625 Duo + Warfarin",
    medicines: [
      { name: "Augmentin 625 Duo Tablet", ingredients: ["amoxicillin", "clavulanic acid"] },
      { name: "Warfarin", ingredients: ["warfarin"] },
    ],
  },
  {
    label: "Azithral 500 + Erythromycin",
    medicines: [
      { name: "Azithral 500 Tablet", ingredients: ["azithromycin"] },
      { name: "Erythromycin", ingredients: ["erythromycin"] },
    ],
  },
  {
    label: "Zerodol-P + Warfarin",
    medicines: [
      { name: "Zerodol-P Tablet", ingredients: ["aceclofenac", "acetaminophen"] },
      { name: "Warfarin", ingredients: ["warfarin"] },
    ],
  },
  {
    label: "Ibuprofen + Acetylsalicylic acid",
    medicines: [
      { name: "Ibuprofen", ingredients: ["ibuprofen"] },
      { name: "Acetylsalicylic acid", ingredients: ["acetylsalicylic acid"] },
    ],
  },
];

function TechnicalDetails({ pairId, pair, openTech, setOpenTech }) {
  const hasNote = Boolean(pair.note);
  const hasExplanation = Boolean(pair.explanation);
  if (!hasNote && !hasExplanation) return null;

  const isOpen = Boolean(openTech[pairId]);
  return (
    <div className="no-print mt-3 border-t border-slate-200/80 pt-2.5 dark:border-slate-800">
      <button
        type="button"
        aria-expanded={isOpen}
        onClick={() => setOpenTech((prev) => ({ ...prev, [pairId]: !prev[pairId] }))}
        className="inline-flex items-center gap-1 text-xs font-semibold text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-slate-200"
      >
        <span>Technical details (for reviewers)</span>
        {isOpen ? (
          <ChevronUp className="h-3.5 w-3.5" aria-hidden="true" />
        ) : (
          <ChevronDown className="h-3.5 w-3.5" aria-hidden="true" />
        )}
      </button>

      {isOpen && (
        <div className="mt-2.5 space-y-2.5 rounded-xl border border-slate-200 bg-slate-50 p-3.5 text-xs dark:border-slate-800 dark:bg-slate-950">
          <p className="font-semibold text-amber-800 dark:text-amber-300">
            {AUTO_GENERATED_WARNING}
          </p>
          {hasNote && (
            <div>
              <p className="font-semibold text-slate-700 dark:text-slate-300">note:</p>
              <p className="mt-0.5 whitespace-pre-wrap font-mono text-[11px] text-slate-600 dark:text-slate-400">
                {pair.note}
              </p>
            </div>
          )}
          {hasExplanation && (
            <div>
              <p className="font-semibold text-slate-700 dark:text-slate-300">explanation:</p>
              <pre className="mt-1 overflow-x-auto whitespace-pre-wrap rounded bg-white p-2.5 font-mono text-[11px] text-slate-700 dark:bg-slate-900 dark:text-slate-300">
                {JSON.stringify(pair.explanation, null, 2)}
              </pre>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

function RoughGuessScale({ pct }) {
  const totalDots = 10;
  const filledDots = Math.max(0, Math.min(totalDots, Math.round(pct / 10)));

  return (
    <div className="mt-4 rounded-xl border border-purple-200 bg-white/80 p-3.5 dark:border-purple-900 dark:bg-slate-950/60">
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs font-medium text-purple-900 dark:text-purple-200">
        <span>Rough guess</span>
        <span className="font-semibold">About {pct} in 100</span>
      </div>
      <div
        role="img"
        aria-label={`Rough guess scale: about ${pct} in 100`}
        className="mt-2.5 flex items-center gap-2"
      >
        <span className="text-[11px] text-slate-500 dark:text-slate-400">Lower</span>
        <div className="relative flex flex-1 items-center justify-between border-b border-dotted border-purple-300 pb-1 dark:border-purple-700">
          {Array.from({ length: totalDots }).map((_, idx) => {
            const filled = idx < filledDots;
            return (
              <span
                key={idx}
                className={`h-2.5 w-2.5 rounded-full border transition ${
                  filled
                    ? "border-purple-600 bg-purple-600 dark:border-purple-400 dark:bg-purple-400"
                    : "border-purple-300 bg-transparent dark:border-purple-700"
                }`}
              />
            );
          })}
        </div>
        <span className="text-[11px] text-slate-500 dark:text-slate-400">Higher</span>
      </div>
    </div>
  );
}

export default function CheckPage({ useMock }) {
  const [query, setQuery] = useState("");
  const [suggestions, setSuggestions] = useState([]);
  const [searching, setSearching] = useState(false);
  const [searchErr, setSearchErr] = useState("");
  const [dropdownOpen, setDropdownOpen] = useState(false);

  const [selectedMeds, setSelectedMeds] = useState([]);
  const [newIngDrafts, setNewIngDrafts] = useState({});

  const [checking, setChecking] = useState(false);
  const [checkErr, setCheckErr] = useState("");
  const [result, setResult] = useState(null);
  const [guessesOpen, setGuessesOpen] = useState(false);
  const [openTech, setOpenTech] = useState({});

  const dropdownRef = useRef(null);
  const searchInputRef = useRef(null);

  useEffect(() => {
    const handleOutside = (e) => {
      if (dropdownRef.current && !dropdownRef.current.contains(e.target)) {
        setDropdownOpen(false);
      }
    };
    document.addEventListener("mousedown", handleOutside);
    return () => document.removeEventListener("mousedown", handleOutside);
  }, []);

  useEffect(() => {
    const q = query.trim();
    if (!q) {
      setSuggestions([]);
      setSearchErr("");
      return;
    }
    const timer = setTimeout(async () => {
      setSearching(true);
      setSearchErr("");
      try {
        const rows = await searchMedicines(q, { useMock });
        setSuggestions(rows);
        setDropdownOpen(true);
      } catch (err) {
        setSearchErr(err.message || "Could not search medicines.");
      } finally {
        setSearching(false);
      }
    }, 220);
    return () => clearTimeout(timer);
  }, [query, useMock]);

  const addMedicine = (name, ingredients = null) => {
    const cleanName = name.trim();
    if (!cleanName) return;
    if (selectedMeds.some((m) => m.name.toLowerCase() === cleanName.toLowerCase())) {
      setQuery("");
      setDropdownOpen(false);
      return;
    }
    setSelectedMeds((prev) => [
      ...prev,
      {
        id: `${cleanName}-${Date.now()}-${Math.random()}`,
        name: cleanName,
        ingredientsOverride: ingredients ? [...ingredients] : null,
        previewIngredients: ingredients ? [...ingredients] : [],
      },
    ]);
    setQuery("");
    setSuggestions([]);
    setDropdownOpen(false);
    setCheckErr("");
  };

  const addMultipleMedicines = (items) => {
    setSelectedMeds((prev) => {
      const existing = new Set(prev.map((m) => m.name.toLowerCase()));
      const next = [...prev];
      for (const item of items) {
        const cleanName = (item.name || "").trim();
        if (!cleanName || existing.has(cleanName.toLowerCase())) continue;
        existing.add(cleanName.toLowerCase());
        next.push({
          id: `${cleanName}-${Date.now()}-${Math.random()}`,
          name: cleanName,
          ingredientsOverride: item.ingredients ? [...item.ingredients] : null,
          previewIngredients: item.ingredients ? [...item.ingredients] : [],
        });
      }
      return next;
    });
    setResult(null);
    setCheckErr("");
  };

  const removeMedicine = (id) => {
    setSelectedMeds((prev) => prev.filter((m) => m.id !== id));
    setResult(null);
  };

  const removeIngredientFromMed = (medId, ingIdx) => {
    setSelectedMeds((prev) =>
      prev.map((m) => {
        if (m.id !== medId) return m;
        const base = m.ingredientsOverride ?? m.previewIngredients;
        const next = base.filter((_, idx) => idx !== ingIdx);
        return { ...m, ingredientsOverride: next, previewIngredients: next };
      })
    );
  };

  const addIngredientToMed = (medId) => {
    const raw = (newIngDrafts[medId] || "").trim().toLowerCase();
    if (!raw) return;
    setSelectedMeds((prev) =>
      prev.map((m) => {
        if (m.id !== medId) return m;
        const base = m.ingredientsOverride ?? m.previewIngredients;
        if (base.includes(raw)) return m;
        const next = [...base, raw];
        return { ...m, ingredientsOverride: next, previewIngredients: next };
      })
    );
    setNewIngDrafts((prev) => ({ ...prev, [medId]: "" }));
  };

  const loadPreset = (preset) => {
    setSelectedMeds(
      preset.medicines.map((m, idx) => ({
        id: `preset-${idx}-${Date.now()}`,
        name: m.name,
        ingredientsOverride: null,
        previewIngredients: [...m.ingredients],
      }))
    );
    setResult(null);
    setCheckErr("");
    setOpenTech({});
  };

  const handleCheck = async () => {
    if (selectedMeds.length === 0) {
      setCheckErr("Add at least two medicines (or a combination medicine) first.");
      return;
    }
    setChecking(true);
    setCheckErr("");
    setOpenTech({});
    try {
      const payload = selectedMeds.map((m) => ({
        name: m.name,
        ingredients_override: m.ingredientsOverride,
      }));
      const data = await checkInteractions(payload, { useMock });
      setResult(data);

      // Sync matched ingredients back so the confirm step displays exact confidence & edits
      setSelectedMeds((prev) =>
        prev.map((med, idx) => {
          const matchedItem = data.matched[idx];
          if (!matchedItem) return med;
          return {
            ...med,
            matchedMeta: matchedItem,
            previewIngredients: matchedItem.ingredients.map((i) => i.name),
          };
        })
      );
    } catch (err) {
      setCheckErr(err.message || "Failed to check interactions.");
      setResult(null);
    } finally {
      setChecking(false);
    }
  };

  const plainWords = (() => {
    if (!result) return null;
    const rank = { Major: 0, Moderate: 1, Minor: 2, Unknown: 3 };
    const knownPairs = result.pairs
      .filter((p) => p.status === "known")
      .sort((a, b) => (rank[a.severity] ?? 4) - (rank[b.severity] ?? 4));
    const notRecorded = result.pairs
      .filter((p) => p.status !== "known")
      .sort((a, b) => (b.probability_major ?? -1) - (a.probability_major ?? -1));
    const majorCount = knownPairs.filter((p) => p.severity === "Major").length;
    return {
      lead: formatPlainWordsLead(majorCount, knownPairs.length),
      extra: formatNotRecordedCount(notRecorded.length),
      knownPairs,
      notRecorded,
    };
  })();

  return (
    <div className="space-y-6">
      {/* Step 1: Search & Select Medicines */}
      <section className="no-print rounded-2xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <div className="flex flex-col gap-1 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 className="text-lg font-semibold text-slate-900 dark:text-white">
              1. Enter medicines
            </h2>
            <p className="text-sm text-slate-600 dark:text-slate-400">
              Search Indian brand names (from 253k+ products) or generic ingredient names.
            </p>
          </div>
          {useMock && (
            <span className="inline-flex items-center rounded-full border border-amber-300 bg-amber-50 px-2.5 py-0.5 text-xs font-medium text-amber-800 dark:border-amber-800 dark:bg-amber-950/50 dark:text-amber-200">
              Demo data mode
            </span>
          )}
        </div>

        <div className="relative mt-4" ref={dropdownRef}>
          <label htmlFor="medicine-search" className="sr-only">
            Search Indian brand or generic medicine
          </label>
          <div className="flex gap-2">
            <div className="relative flex-1">
              <Search
                className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400"
                aria-hidden="true"
              />
              <input
                ref={searchInputRef}
                id="medicine-search"
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                onFocus={() => suggestions.length > 0 && setDropdownOpen(true)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && query.trim()) {
                    e.preventDefault();
                    addMedicine(query);
                  }
                }}
                placeholder="Type brand or generic name (e.g., Augmentin, Azithral, Warfarin)..."
                className="w-full rounded-xl border border-slate-300 bg-white py-2.5 pl-10 pr-10 text-sm text-slate-900 placeholder:text-slate-400 focus:border-teal-600 focus:outline-none focus:ring-2 focus:ring-teal-500/20 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100"
              />
              {searching && (
                <Loader2
                  className="absolute right-3 top-1/2 h-4 w-4 -translate-y-1/2 animate-spin text-teal-600"
                  aria-label="Searching"
                />
              )}
            </div>
            <button
              type="button"
              onClick={() => addMedicine(query)}
              disabled={!query.trim()}
              className="inline-flex items-center gap-1.5 rounded-xl bg-slate-100 px-4 py-2.5 text-sm font-medium text-slate-800 transition hover:bg-slate-200 disabled:opacity-40 dark:bg-slate-800 dark:text-slate-100 dark:hover:bg-slate-700"
            >
              <Plus className="h-4 w-4" aria-hidden="true" />
              <span>Add</span>
            </button>
          </div>

          {searchErr && (
            <p className="mt-1.5 text-xs text-red-600 dark:text-red-400">{searchErr}</p>
          )}

          {dropdownOpen && suggestions.length > 0 && (
            <ul
              role="listbox"
              aria-label="Medicine suggestions"
              className="absolute z-20 mt-1.5 max-h-72 w-full overflow-y-auto rounded-xl border border-slate-200 bg-white p-1.5 shadow-lg dark:border-slate-700 dark:bg-slate-900"
            >
              {suggestions.map((item) => (
                <li key={item.brand}>
                  <button
                    type="button"
                    onClick={() => addMedicine(item.brand, item.ingredients)}
                    className="flex w-full items-center justify-between rounded-lg px-3 py-2 text-left text-sm hover:bg-teal-50 dark:hover:bg-teal-950/50"
                  >
                    <span className="font-medium text-slate-900 dark:text-slate-100">
                      {item.brand}
                    </span>
                    <span className="ml-3 truncate text-xs text-slate-500 dark:text-slate-400">
                      {item.ingredients.join(" + ") || "No composition listed"}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>

        {/* Sample presets */}
        <div className="mt-4 flex flex-wrap items-center gap-2">
          <span className="text-xs font-medium text-slate-500 dark:text-slate-400">
            Quick examples:
          </span>
          {PRESETS.map((p) => (
            <button
              key={p.label}
              type="button"
              onClick={() => loadPreset(p)}
              className="rounded-full border border-slate-200 bg-slate-50 px-3 py-1 text-xs font-medium text-slate-700 transition hover:border-teal-400 hover:bg-teal-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:border-teal-700"
            >
              {p.label}
            </button>
          ))}
        </div>

        {/* Selected medicine chips */}
        {selectedMeds.length > 0 && (
          <div className="mt-4 flex flex-wrap gap-2">
            {selectedMeds.map((med) => (
              <span
                key={med.id}
                className="inline-flex items-center gap-2 rounded-full border border-teal-200 bg-teal-50/70 px-3 py-1.5 text-sm font-medium text-teal-900 dark:border-teal-800 dark:bg-teal-950/60 dark:text-teal-100"
              >
                <span>{med.name}</span>
                <button
                  type="button"
                  onClick={() => removeMedicine(med.id)}
                  aria-label={`Remove ${med.name}`}
                  className="rounded-full p-0.5 text-teal-700 hover:bg-teal-200/70 dark:text-teal-300 dark:hover:bg-teal-900"
                >
                  <X className="h-3.5 w-3.5" aria-hidden="true" />
                </button>
              </span>
            ))}
          </div>
        )}

        <PrescriptionUpload
          useMock={useMock}
          onAddMedicines={addMultipleMedicines}
          onFocusManualSearch={() => searchInputRef.current?.focus()}
        />
      </section>

      {/* Step 2: Confirm Ingredients */}
      <section className="no-print rounded-2xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 className="text-lg font-semibold text-slate-900 dark:text-white">
              2. Confirm active ingredients
            </h2>
            <p className="text-sm text-slate-600 dark:text-slate-400">
              Review resolved ingredients and match confidence, or edit before checking.
            </p>
          </div>
          <button
            type="button"
            onClick={handleCheck}
            disabled={checking || selectedMeds.length === 0}
            className="inline-flex items-center justify-center gap-2 rounded-xl bg-teal-700 px-5 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-teal-800 focus:outline-none focus:ring-2 focus:ring-teal-500 focus:ring-offset-2 disabled:opacity-50 dark:bg-teal-600 dark:hover:bg-teal-500"
          >
            {checking && <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />}
            <span>{checking ? "Checking..." : "Check interactions"}</span>
          </button>
        </div>

        {checkErr && (
          <div
            role="alert"
            className="mt-4 rounded-xl border border-red-300 bg-red-50 px-4 py-3 text-sm text-red-800 dark:border-red-800 dark:bg-red-950/60 dark:text-red-200"
          >
            {checkErr}
          </div>
        )}

        {selectedMeds.length === 0 ? (
          <p className="mt-4 rounded-xl border border-dashed border-slate-200 py-6 text-center text-sm text-slate-500 dark:border-slate-800 dark:text-slate-400">
            No medicines added yet. Select at least two medicines above (or pick a quick example).
          </p>
        ) : (
          <div className="mt-4 grid gap-3 sm:grid-cols-2">
            {selectedMeds.map((med) => {
              const ings = med.ingredientsOverride ?? med.previewIngredients;
              const matchedIngs = med.matchedMeta?.ingredients || [];
              return (
                <div
                  key={med.id}
                  className="rounded-xl border border-slate-200 bg-slate-50/70 p-4 dark:border-slate-800 dark:bg-slate-950/50"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <p className="text-sm font-semibold text-slate-900 dark:text-white">
                        {med.name}
                      </p>
                      {med.matchedMeta?.brand_match && (
                        <p className="text-xs text-slate-500 dark:text-slate-400">
                          Matched brand: {med.matchedMeta.brand_match}
                        </p>
                      )}
                    </div>
                    <button
                      type="button"
                      onClick={() => removeMedicine(med.id)}
                      className="text-xs font-medium text-slate-500 hover:text-red-600 dark:text-slate-400"
                    >
                      Remove
                    </button>
                  </div>

                  <div className="mt-3 flex flex-wrap gap-1.5">
                    {ings.length === 0 && (
                      <span className="text-xs italic text-slate-500">
                        Ingredients resolved on check
                      </span>
                    )}
                    {ings.map((ing, idx) => {
                      const info = matchedIngs[idx];
                      const confLabel = info
                        ? info.match_confidence > 0
                          ? `${Math.round(info.match_confidence * 100)}% DDInter`
                          : info.has_structure
                            ? "Chemical text only"
                            : "Not matched"
                        : null;
                      return (
                        <span
                          key={`${ing}-${idx}`}
                          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-800 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200"
                        >
                          <span>{ing}</span>
                          {confLabel && (
                            <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-semibold text-slate-600 dark:bg-slate-800 dark:text-slate-300">
                              {confLabel}
                            </span>
                          )}
                          <button
                            type="button"
                            onClick={() => removeIngredientFromMed(med.id, idx)}
                            aria-label={`Remove ingredient ${ing}`}
                            className="text-slate-400 hover:text-red-600"
                          >
                            <X className="h-3 w-3" aria-hidden="true" />
                          </button>
                        </span>
                      );
                    })}
                  </div>

                  <div className="mt-3 flex gap-1.5">
                    <input
                      type="text"
                      value={newIngDrafts[med.id] || ""}
                      onChange={(e) =>
                        setNewIngDrafts((prev) => ({ ...prev, [med.id]: e.target.value }))
                      }
                      onKeyDown={(e) => {
                        if (e.key === "Enter") {
                          e.preventDefault();
                          addIngredientToMed(med.id);
                        }
                      }}
                      placeholder="Add/override ingredient..."
                      className="flex-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-xs text-slate-800 focus:border-teal-500 focus:outline-none dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
                    />
                    <button
                      type="button"
                      onClick={() => addIngredientToMed(med.id)}
                      className="rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200"
                    >
                      Add
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </section>

      {/* Step 3: Results. Print stylesheet keeps this section and hides the steps above. */}
      {result && plainWords && (
        <section id="results-print" className="space-y-4">
          <div className="print-card flex flex-col gap-3 rounded-2xl border border-slate-200 bg-white px-6 py-4 shadow-sm sm:flex-row sm:items-center sm:justify-between dark:border-slate-800 dark:bg-slate-900">
            <div>
              <h2 className="text-lg font-semibold text-slate-900 dark:text-white">
                3. Interaction check results
              </h2>
              <p className="text-sm text-slate-600 dark:text-slate-300">
                {result.pairs.length} combination{result.pairs.length === 1 ? "" : "s"} checked
              </p>
            </div>
            <button
              type="button"
              onClick={() => window.print()}
              className="no-print inline-flex items-center justify-center gap-2 rounded-xl border border-slate-300 bg-white px-3.5 py-2 text-sm font-semibold text-slate-800 hover:bg-slate-50 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-100 dark:hover:bg-slate-700"
            >
              <Printer className="h-4 w-4" aria-hidden="true" />
              Print / save as PDF
            </button>
          </div>

          <div className="print-card rounded-2xl border border-teal-200 bg-teal-50/70 px-6 py-4 dark:border-teal-900 dark:bg-teal-950/30">
            <h3 className="text-sm font-semibold text-teal-950 dark:text-teal-100">
              In plain words
            </h3>
            <p className="mt-2 text-sm leading-relaxed text-slate-800 dark:text-slate-200">
              {plainWords.lead}
            </p>
            <p className="mt-2 text-sm leading-relaxed text-slate-800 dark:text-slate-200">
              {plainWords.extra}
            </p>
          </div>

          {result.pairs.length === 0 ? (
            <div className="print-card rounded-2xl border border-slate-200 bg-white p-6 text-center text-sm text-slate-600 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-300">
              No distinct ingredient pairs were found across the entered medicines.
            </div>
          ) : (
            <div className="space-y-6">
              {plainWords.knownPairs.length > 0 && (
                <div className="space-y-3">
                  <h3 className="text-base font-semibold text-slate-900 dark:text-white">
                    Recorded interactions
                  </h3>
                  {plainWords.knownPairs.map((pair, idx) => {
                    const pairId = `known-${pair.a}-${pair.b}-${idx}`;
                    const meaning = SEVERITY_TEXTS[pair.severity] || SEVERITY_TEXTS.Unknown;
                    return (
                      <article
                        key={pairId}
                        className="print-card rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900"
                      >
                        <div className="flex flex-wrap items-start justify-between gap-3">
                          <h4 className="text-base font-semibold capitalize text-slate-900 dark:text-white">
                            {pair.a} + {pair.b}
                          </h4>
                          <SeverityBadge severity={pair.severity || "Unknown"} />
                        </div>
                        <p className="mt-3 text-sm leading-relaxed text-slate-700 dark:text-slate-300">
                          {meaning}
                        </p>
                        <p className="mt-2.5 text-sm leading-relaxed text-slate-700 dark:text-slate-300">
                          {RECORDED_PAIR_GENERIC_LINE}
                        </p>
                        <p className="mt-2 text-xs text-slate-600 dark:text-slate-400">
                          {DDINTER_ATTRIBUTION}
                        </p>
                        <TechnicalDetails
                          pairId={pairId}
                          pair={pair}
                          openTech={openTech}
                          setOpenTech={setOpenTech}
                        />
                      </article>
                    );
                  })}
                </div>
              )}

              {plainWords.notRecorded.length > 0 && (
                <div className="print-card rounded-2xl border border-dashed border-purple-300 bg-white shadow-sm dark:border-purple-800 dark:bg-slate-900">
                  <h3 className="sr-only">Not in our database</h3>
                  <button
                    type="button"
                    aria-expanded={guessesOpen}
                    onClick={() => setGuessesOpen((v) => !v)}
                    className="no-print flex w-full items-center justify-between gap-3 px-5 py-4 text-left"
                  >
                    <span>
                      <span className="block text-base font-semibold text-slate-900 dark:text-white">
                        Computer estimates (rough guesses)
                      </span>
                      <span className="mt-0.5 block text-xs text-slate-500 dark:text-slate-400">
                        {plainWords.notRecorded.length} combination
                        {plainWords.notRecorded.length === 1 ? "" : "s"} not in our database
                      </span>
                    </span>
                    {guessesOpen ? (
                      <ChevronUp className="h-4 w-4 shrink-0 text-slate-500" aria-hidden="true" />
                    ) : (
                      <ChevronDown className="h-4 w-4 shrink-0 text-slate-500" aria-hidden="true" />
                    )}
                  </button>
                  <div className="print-show hidden px-5 pb-2 pt-4">
                    <p className="text-base font-semibold text-slate-900">
                      Computer estimates (rough guesses)
                    </p>
                  </div>

                  <div className={`${guessesOpen ? "block" : "hidden"} print-show space-y-3 px-5 pb-5`}>
                    {plainWords.notRecorded.map((pair, idx) => {
                      const pairId = `guess-${pair.a}__${pair.b}__${idx}`;
                      const abstained = pair.abstained || pair.status === "unknown" || pair.probability_major == null;
                      const pct = pair.probability_major != null ? Math.round(pair.probability_major * 100) : null;
                      return (
                        <article
                          key={pairId}
                          className="print-card rounded-xl border border-dashed border-purple-300 bg-purple-50/40 p-4 dark:border-purple-800 dark:bg-purple-950/20"
                        >
                          <h4 className="text-base font-semibold capitalize text-slate-900 dark:text-white">
                            {pair.a} + {pair.b}
                          </h4>
                          <p className="mt-1 text-sm font-semibold text-slate-800 dark:text-slate-200">
                            Not in our database
                          </p>
                          {abstained ? (
                            <p className="mt-2 text-sm leading-relaxed text-slate-700 dark:text-slate-300">
                              {UNKNOWN_PAIR_TEXT}
                            </p>
                          ) : (
                            <>
                              <p className="mt-2 text-sm leading-relaxed text-slate-700 dark:text-slate-300">
                                {formatRoughGuessText(pct)}
                              </p>
                              <RoughGuessScale pct={pct} />
                            </>
                          )}

                          <TechnicalDetails
                            pairId={pairId}
                            pair={pair}
                            openTech={openTech}
                            setOpenTech={setOpenTech}
                          />
                        </article>
                      );
                    })}
                  </div>
                </div>
              )}
            </div>
          )}
        </section>
      )}
    </div>
  );
}
