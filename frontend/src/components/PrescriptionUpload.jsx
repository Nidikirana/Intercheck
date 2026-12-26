import { useEffect, useRef, useState } from "react";
import {
  AlertCircle,
  AlertTriangle,
  Camera,
  CheckCircle2,
  Edit3,
  Loader2,
  Plus,
  Search,
  Trash2,
  Upload,
} from "lucide-react";
import { PrescriptionApiError, parsePrescription, searchMedicines } from "../api/client";
import { PRESCRIPTION_COPY } from "../content/copy";

const MAX_BYTES = 8 * 1024 * 1024;
const ALLOWED_TYPES = new Set(["image/jpeg", "image/png"]);

function ConfidenceBadge({ level }) {
  const styles = {
    high: {
      cls: "border-teal-300 bg-teal-50 text-teal-900 dark:border-teal-800 dark:bg-teal-950/60 dark:text-teal-200",
      Icon: CheckCircle2,
      label: PRESCRIPTION_COPY.confidenceLabels.high,
    },
    medium: {
      cls: "border-amber-300 bg-amber-50 text-amber-900 dark:border-amber-800 dark:bg-amber-950/60 dark:text-amber-200",
      Icon: AlertTriangle,
      label: PRESCRIPTION_COPY.confidenceLabels.medium,
    },
    low: {
      cls: "border-slate-300 bg-slate-100 text-slate-800 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200",
      Icon: AlertCircle,
      label: PRESCRIPTION_COPY.confidenceLabels.low,
    },
  };
  const cfg = styles[level] || styles.low;
  const Icon = cfg.Icon;
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-xs font-semibold ${cfg.cls}`}
    >
      <Icon className="h-3.5 w-3.5" aria-hidden="true" />
      <span>{cfg.label}</span>
    </span>
  );
}

function buildRowState(item, idx) {
  const options = [];
  if (item.best_match) options.push(item.best_match);
  for (const alt of item.alternatives || []) {
    if (!options.some((o) => o.brand.toLowerCase() === alt.brand.toLowerCase())) {
      options.push(alt);
    }
  }
  const chosenBrand = item.best_match?.brand || "";
  const chosenIngredients = item.best_match?.ingredients || [];
  return {
    id: `rx-${idx}-${Date.now()}`,
    rawText: item.raw_text,
    cleanedText: item.cleaned_text,
    confidence: item.confidence || "low",
    needsReview: Boolean(item.needs_review),
    checked: !item.needs_review && Boolean(item.best_match),
    options,
    selectedBrand: chosenBrand,
    selectedIngredients: chosenIngredients,
    editing: false,
    editQuery: chosenBrand || item.cleaned_text || "",
    editResults: [],
    editLoading: false,
  };
}

export default function PrescriptionUpload({ useMock, onAddMedicines, onFocusManualSearch }) {
  const fileInputRef = useRef(null);
  const [dragging, setDragging] = useState(false);
  const [previewUrl, setPreviewUrl] = useState("");
  const [fileName, setFileName] = useState("");
  const [loading, setLoading] = useState(false);
  const [errorCode, setErrorCode] = useState("");
  const [rows, setRows] = useState([]);
  const [isDemoResponse, setIsDemoResponse] = useState(false);
  const [warnings, setWarnings] = useState([]);
  const [selectionHint, setSelectionHint] = useState("");

  useEffect(() => {
    return () => {
      if (previewUrl) URL.revokeObjectURL(previewUrl);
    };
  }, [previewUrl]);

  const clearPhoto = () => {
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    setPreviewUrl("");
    setFileName("");
    setErrorCode("");
    setRows([]);
    setWarnings([]);
    setIsDemoResponse(false);
    setSelectionHint("");
    if (fileInputRef.current) fileInputRef.current.value = "";
  };

  const handleFile = async (file) => {
    if (!file) return;
    setErrorCode("");
    setRows([]);
    setWarnings([]);
    setSelectionHint("");
    setIsDemoResponse(false);

    if (!ALLOWED_TYPES.has(file.type)) {
      const nameLower = (file.name || "").toLowerCase();
      if (!nameLower.endsWith(".jpg") && !nameLower.endsWith(".jpeg") && !nameLower.endsWith(".png")) {
        setErrorCode("wrong_type");
        return;
      }
    }
    if (file.size > MAX_BYTES) {
      setErrorCode("file_too_large");
      return;
    }

    if (previewUrl) URL.revokeObjectURL(previewUrl);
    const nextUrl = URL.createObjectURL(file);
    setPreviewUrl(nextUrl);
    setFileName(file.name);
    setLoading(true);

    try {
      const data = await parsePrescription(file, { useMock });
      setIsDemoResponse(Boolean(data._mock));
      setWarnings(Array.isArray(data.warnings) ? data.warnings : []);
      const items = Array.isArray(data.items) ? data.items : [];
      if (items.length === 0) {
        setErrorCode("no_medicines");
      } else {
        setRows(items.map((item, idx) => buildRowState(item, idx)));
      }
    } catch (err) {
      if (err instanceof PrescriptionApiError && PRESCRIPTION_COPY.errors[err.code]) {
        setErrorCode(err.code);
      } else {
        setErrorCode("server_unavailable");
      }
    } finally {
      setLoading(false);
    }
  };

  const toggleRow = (id) => {
    setSelectionHint("");
    setRows((prev) =>
      prev.map((row) => (row.id === id ? { ...row, checked: !row.checked } : row))
    );
  };

  const selectOption = (id, brandName) => {
    setRows((prev) =>
      prev.map((row) => {
        if (row.id !== id) return row;
        const found = row.options.find((o) => o.brand === brandName);
        if (!found) return row;
        return {
          ...row,
          selectedBrand: found.brand,
          selectedIngredients: found.ingredients || [],
          checked: true,
        };
      })
    );
  };

  const toggleEdit = (id) => {
    setRows((prev) =>
      prev.map((row) =>
        row.id === id ? { ...row, editing: !row.editing, editResults: [] } : row
      )
    );
  };

  const runEditSearch = async (id, nextQuery) => {
    setRows((prev) =>
      prev.map((row) =>
        row.id === id ? { ...row, editQuery: nextQuery, editLoading: nextQuery.trim().length > 0 } : row
      )
    );
    const q = nextQuery.trim();
    if (!q) {
      setRows((prev) =>
        prev.map((row) => (row.id === id ? { ...row, editResults: [], editLoading: false } : row))
      );
      return;
    }
    try {
      const results = await searchMedicines(q, { useMock: useMock || isDemoResponse });
      setRows((prev) =>
        prev.map((row) =>
          row.id === id && row.editQuery.trim() === q
            ? { ...row, editResults: results.slice(0, 6), editLoading: false }
            : row
        )
      );
    } catch {
      setRows((prev) =>
        prev.map((row) => (row.id === id ? { ...row, editResults: [], editLoading: false } : row))
      );
    }
  };

  const applyManualMatch = (id, brand, ingredients) => {
    setRows((prev) =>
      prev.map((row) => {
        if (row.id !== id) return row;
        const nextOptions = row.options.some((o) => o.brand === brand)
          ? row.options
          : [{ brand, ingredients, score: 1.0 }, ...row.options];
        return {
          ...row,
          options: nextOptions,
          selectedBrand: brand,
          selectedIngredients: ingredients || [],
          checked: true,
          editing: false,
          editQuery: brand,
          editResults: [],
        };
      })
    );
  };

  const handleAddSelected = () => {
    const chosen = rows
      .filter((r) => r.checked && (r.selectedBrand || r.cleanedText))
      .map((r) => ({
        name: r.selectedBrand || r.cleanedText,
        ingredients: r.selectedIngredients.length > 0 ? r.selectedIngredients : null,
      }));
    if (chosen.length === 0) {
      setSelectionHint(PRESCRIPTION_COPY.noItemsSelected);
      return;
    }
    onAddMedicines(chosen);
    clearPhoto();
  };

  const selectedCount = rows.filter((r) => r.checked && (r.selectedBrand || r.cleanedText)).length;

  return (
    <div className="mt-5 border-t border-slate-200 pt-5 dark:border-slate-800">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm font-semibold text-slate-900 dark:text-white">
          {PRESCRIPTION_COPY.sectionTitle}
        </p>
        {isDemoResponse && (
          <span className="inline-flex items-center rounded-full border border-amber-300 bg-amber-50 px-2.5 py-0.5 text-xs font-medium text-amber-800 dark:border-amber-800 dark:bg-amber-950/50 dark:text-amber-200">
            {PRESCRIPTION_COPY.demoBadge}
          </span>
        )}
      </div>

      {/* Upload drop-zone */}
      <div
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragging(false);
          const dropped = e.dataTransfer.files?.[0];
          handleFile(dropped);
        }}
        className={`mt-3 rounded-xl border-2 border-dashed p-4 transition ${
          dragging
            ? "border-teal-600 bg-teal-50/70 dark:border-teal-500 dark:bg-teal-950/40"
            : "border-slate-300 bg-slate-50/70 dark:border-slate-700 dark:bg-slate-950/40"
        }`}
      >
        <input
          ref={fileInputRef}
          id="prescription-file-input"
          type="file"
          accept="image/jpeg,image/png,.jpg,.jpeg,.png"
          capture="environment"
          className="sr-only"
          onChange={(e) => handleFile(e.target.files?.[0])}
        />

        <div className="flex flex-col items-center gap-3 text-center sm:flex-row sm:text-left">
          <div className="flex flex-1 flex-col gap-1">
            <div className="flex flex-wrap items-center justify-center gap-2 sm:justify-start">
              <button
                type="button"
                onClick={() => fileInputRef.current?.click()}
                className="inline-flex items-center gap-2 rounded-xl bg-teal-700 px-4 py-2 text-sm font-semibold text-white transition hover:bg-teal-800 focus:outline-none focus:ring-2 focus:ring-teal-500/40 dark:bg-teal-600 dark:hover:bg-teal-500"
              >
                <Upload className="h-4 w-4" aria-hidden="true" />
                <span>{PRESCRIPTION_COPY.uploadButton}</span>
              </button>
              <span className="inline-flex items-center gap-1 text-xs text-slate-600 dark:text-slate-400">
                <Camera className="h-3.5 w-3.5" aria-hidden="true" />
                <span>{PRESCRIPTION_COPY.mobileHint}</span>
              </span>
            </div>
            <p className="text-xs text-slate-600 dark:text-slate-400">
              {PRESCRIPTION_COPY.dropHint}
            </p>
            <p className="text-[11px] text-slate-500 dark:text-slate-400">
              {PRESCRIPTION_COPY.privacyNote}
            </p>
          </div>

          {previewUrl && (
            <div className="flex items-center gap-3 rounded-lg border border-slate-200 bg-white p-2 dark:border-slate-700 dark:bg-slate-900">
              <img
                src={previewUrl}
                alt={`Preview of ${fileName}`}
                className="h-14 w-14 rounded object-cover"
              />
              <div className="max-w-[140px] text-left">
                <p className="truncate text-xs font-medium text-slate-800 dark:text-slate-200">
                  {fileName}
                </p>
                <button
                  type="button"
                  onClick={clearPhoto}
                  className="mt-1 inline-flex items-center gap-1 text-xs font-medium text-red-700 hover:underline dark:text-red-400"
                >
                  <Trash2 className="h-3 w-3" aria-hidden="true" />
                  <span>{PRESCRIPTION_COPY.removePhoto}</span>
                </button>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Loading */}
      {loading && (
        <div
          role="status"
          className="mt-3 flex items-center gap-2 rounded-xl border border-slate-200 bg-white p-4 text-sm text-slate-700 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-200"
        >
          <Loader2 className="h-4 w-4 animate-spin text-teal-600" aria-hidden="true" />
          <span>{PRESCRIPTION_COPY.readingLabel}</span>
        </div>
      )}

      {/* Error state */}
      {!loading && errorCode && (
        <div
          role="alert"
          className="mt-3 rounded-xl border border-amber-300 bg-amber-50 p-4 text-sm text-amber-900 dark:border-amber-800 dark:bg-amber-950/50 dark:text-amber-200"
        >
          <p className="flex items-start gap-2 font-medium">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <span>{PRESCRIPTION_COPY.errors[errorCode]}</span>
          </p>
          <button
            type="button"
            onClick={() => {
              clearPhoto();
              onFocusManualSearch?.();
            }}
            className="mt-2 text-xs font-semibold underline hover:no-underline"
          >
            {PRESCRIPTION_COPY.tryAgainOrType}
          </button>
        </div>
      )}

      {/* Review panel */}
      {!loading && rows.length > 0 && (
        <div className="mt-4 space-y-3">
          <div className="rounded-xl border border-amber-300 bg-amber-50 p-3.5 text-sm text-amber-950 dark:border-amber-800 dark:bg-amber-950/50 dark:text-amber-100">
            <p className="flex items-start gap-2 font-medium leading-relaxed">
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
              <span>{PRESCRIPTION_COPY.autoNotice}</span>
            </p>
          </div>

          <section
            aria-labelledby="medicines-found-heading"
            className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3
                id="medicines-found-heading"
                className="text-base font-semibold text-slate-900 dark:text-white"
              >
                {PRESCRIPTION_COPY.panelTitle}
              </h3>
              <button
                type="button"
                onClick={handleAddSelected}
                className="inline-flex items-center gap-1.5 rounded-xl bg-teal-700 px-3.5 py-2 text-xs font-semibold text-white transition hover:bg-teal-800 dark:bg-teal-600 dark:hover:bg-teal-500"
              >
                <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                <span>
                  {PRESCRIPTION_COPY.addSelectedButton} ({selectedCount})
                </span>
              </button>
            </div>

            {selectionHint && (
              <p className="mt-2 text-xs font-medium text-amber-700 dark:text-amber-300">
                {selectionHint}
              </p>
            )}

            <ul className="mt-3 divide-y divide-slate-200 dark:divide-slate-800">
              {rows.map((row) => (
                <li key={row.id} className="py-3.5 first:pt-1 last:pb-1">
                  <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                    <div className="flex flex-1 items-start gap-3">
                      <input
                        id={`check-${row.id}`}
                        type="checkbox"
                        checked={row.checked}
                        onChange={() => toggleRow(row.id)}
                        className="mt-1 h-4 w-4 rounded border-slate-300 text-teal-700 focus:ring-teal-500"
                      />
                      <div className="min-w-0 flex-1 space-y-1">
                        <div className="flex flex-wrap items-center gap-2">
                          <label
                            htmlFor={`check-${row.id}`}
                            className="text-xs text-slate-600 dark:text-slate-400"
                          >
                            {PRESCRIPTION_COPY.readFromImageLabel}{" "}
                            <span className="font-mono text-slate-800 dark:text-slate-200">
                              {row.rawText}
                            </span>
                          </label>
                          <ConfidenceBadge level={row.confidence} />
                          {row.needsReview && (
                            <span className="inline-flex items-center gap-1 rounded-full border border-amber-300 bg-amber-50 px-2 py-0.5 text-[11px] font-medium text-amber-900 dark:border-amber-800 dark:bg-amber-950/60 dark:text-amber-200">
                              {PRESCRIPTION_COPY.needsReviewLabel}
                            </span>
                          )}
                        </div>

                        {row.selectedBrand ? (
                          <p className="text-sm text-slate-900 dark:text-slate-100">
                            <span className="text-slate-500 dark:text-slate-400">
                              {PRESCRIPTION_COPY.bestMatchLabel}{" "}
                            </span>
                            <span className="font-semibold">{row.selectedBrand}</span>
                          </p>
                        ) : (
                          <p className="text-sm text-slate-600 dark:text-slate-400">
                            {PRESCRIPTION_COPY.noMatchLabel}
                          </p>
                        )}

                        {row.selectedIngredients.length > 0 && (
                          <p className="text-xs text-slate-600 dark:text-slate-400">
                            {PRESCRIPTION_COPY.ingredientsLabel}{" "}
                            {row.selectedIngredients.join(" + ")}
                          </p>
                        )}

                        {row.options.length > 1 && (
                          <div className="pt-1">
                            <label
                              htmlFor={`alt-${row.id}`}
                              className="sr-only"
                            >
                              {PRESCRIPTION_COPY.alternativesLabel}
                            </label>
                            <select
                              id={`alt-${row.id}`}
                              value={row.selectedBrand}
                              onChange={(e) => selectOption(row.id, e.target.value)}
                              className="max-w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-800 focus:border-teal-600 focus:outline-none dark:border-slate-700 dark:bg-slate-950 dark:text-slate-200"
                            >
                              {row.options.map((opt) => (
                                <option key={opt.brand} value={opt.brand}>
                                  {opt.brand} ({Math.round((opt.score || 0) * 100)}%)
                                </option>
                              ))}
                            </select>
                          </div>
                        )}

                        {row.editing && (
                          <div className="mt-2 space-y-1.5 rounded-lg border border-slate-200 bg-slate-50 p-2.5 dark:border-slate-700 dark:bg-slate-950">
                            <div className="relative">
                              <Search
                                className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-400"
                                aria-hidden="true"
                              />
                              <input
                                type="text"
                                value={row.editQuery}
                                onChange={(e) => runEditSearch(row.id, e.target.value)}
                                placeholder={PRESCRIPTION_COPY.editPlaceholder}
                                className="w-full rounded-lg border border-slate-300 bg-white py-1.5 pl-8 pr-8 text-xs text-slate-900 focus:border-teal-600 focus:outline-none dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
                              />
                              {row.editLoading && (
                                <Loader2
                                  className="absolute right-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 animate-spin text-teal-600"
                                  aria-hidden="true"
                                />
                              )}
                            </div>
                            {row.editResults.length > 0 && (
                              <ul className="max-h-40 overflow-y-auto rounded-lg border border-slate-200 bg-white p-1 dark:border-slate-700 dark:bg-slate-900">
                                {row.editResults.map((hit) => (
                                  <li key={hit.brand}>
                                    <button
                                      type="button"
                                      onClick={() =>
                                        applyManualMatch(row.id, hit.brand, hit.ingredients)
                                      }
                                      className="flex w-full items-center justify-between rounded px-2 py-1.5 text-left text-xs hover:bg-teal-50 dark:hover:bg-teal-950/50"
                                    >
                                      <span className="font-medium text-slate-900 dark:text-slate-100">
                                        {hit.brand}
                                      </span>
                                      <span className="ml-2 truncate text-[11px] text-slate-500 dark:text-slate-400">
                                        {(hit.ingredients || []).join(" + ")}
                                      </span>
                                    </button>
                                  </li>
                                ))}
                              </ul>
                            )}
                          </div>
                        )}
                      </div>
                    </div>

                    <button
                      type="button"
                      onClick={() => toggleEdit(row.id)}
                      className="inline-flex shrink-0 items-center gap-1 self-start rounded-lg border border-slate-200 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
                    >
                      <Edit3 className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>
                        {row.editing
                          ? PRESCRIPTION_COPY.doneEditButton
                          : PRESCRIPTION_COPY.editButton}
                      </span>
                    </button>
                  </div>
                </li>
              ))}
            </ul>

            {warnings.length > 0 && (
              <div className="mt-2 space-y-1 border-t border-slate-200 pt-2 dark:border-slate-800">
                {warnings.map((w) => (
                  <p key={w} className="text-[11px] text-slate-500 dark:text-slate-400">
                    {w}
                  </p>
                ))}
              </div>
            )}
          </section>
        </div>
      )}
    </div>
  );
}
