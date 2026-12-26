import { useEffect, useState } from "react";
import { ChevronDown, ChevronUp, Loader2 } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { fetchMetrics } from "../api/client";
import { EVIDENCE_COPY } from "../content/copy";

export default function EvidencePage({ useMock }) {
  const [metrics, setMetrics] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [metricKey, setMetricKey] = useState("AUPRC");
  const [techOpen, setTechOpen] = useState(false);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError("");
    fetchMetrics({ useMock })
      .then((data) => {
        if (active) setMetrics(data);
      })
      .catch((err) => {
        if (active) setError(err.message || "Could not load test results.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [useMock]);

  if (loading) {
    return (
      <div className="flex items-center justify-center gap-2 rounded-2xl border border-slate-200 bg-white py-16 text-sm text-slate-600 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-300">
        <Loader2 className="h-5 w-5 animate-spin text-teal-600" aria-hidden="true" />
        <span>Loading test results...</span>
      </div>
    );
  }

  if (error || !metrics) {
    return (
      <div
        role="alert"
        className="rounded-2xl border border-red-300 bg-red-50 p-6 text-sm text-red-800 dark:border-red-800 dark:bg-red-950/50 dark:text-red-200"
      >
        {error || "Test results are not available right now."}
      </div>
    );
  }

  const barData = metrics.models.map((m) => ({
    name: m.name.replace(" baseline", "").replace(" (LightGBM + MLP)", " (LGBM+MLP)"),
    S0: m[metricKey]?.[0] ?? 0,
    S1: m[metricKey]?.[1] ?? 0,
    S2: m[metricKey]?.[2] ?? 0,
  }));

  const guessingLine = metricKey === "AUROC" ? 0.5 : 0.2;
  const guessingLabel =
    metricKey === "AUROC" ? "Just guessing (about 0.50)" : "Just guessing (about 0.20)";

  const eceBefore = metrics.calibration_details?.ece_overall?.before;
  const eceAfter = metrics.calibration_details?.ece_overall?.after;
  const calibrationWorse =
    typeof eceBefore === "number" && typeof eceAfter === "number" && eceAfter > eceBefore;

  const calData = (metrics.calibration?.bins || []).map((bin, idx) => ({
    bin: `${Math.round(bin * 100)}%`,
    Ideal: metrics.calibration.observed?.[idx] ?? bin,
    Before: metrics.calibration.before?.[idx] ?? null,
    After: metrics.calibration.after?.[idx] ?? null,
  }));

  const rcSplits = metrics.risk_coverage || {};
  const rcCoverages = rcSplits.S0?.coverage || [];
  const rcData = rcCoverages.map((cov, idx) => ({
    coverage: `${Math.round(cov * 100)}%`,
    S0: rcSplits.S0?.accuracy?.[idx] != null ? +(rcSplits.S0.accuracy[idx] * 100).toFixed(1) : null,
    S1: rcSplits.S1?.accuracy?.[idx] != null ? +(rcSplits.S1.accuracy[idx] * 100).toFixed(1) : null,
    S2: rcSplits.S2?.accuracy?.[idx] != null ? +(rcSplits.S2.accuracy[idx] * 100).toFixed(1) : null,
  }));

  return (
    <div className="space-y-6">
      <div className="rounded-2xl border border-slate-200 bg-white p-5 text-sm text-slate-800 shadow-sm dark:border-slate-800 dark:bg-slate-900 dark:text-slate-200">
        <p className="font-semibold text-slate-900 dark:text-white">
          {EVIDENCE_COPY.readFirstTitle}{useMock ? " (Demo data)" : ""}
        </p>
        <ul className="mt-2 list-disc space-y-1.5 pl-5 leading-relaxed">
          {EVIDENCE_COPY.readFirstBullets.map((b) => (
            <li key={b}>{b}</li>
          ))}
        </ul>
      </div>

      {/* Chart 1: Known vs New Medicines */}
      <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold text-slate-900 dark:text-white">
              How well the computer estimate works on known vs. new medicines
            </h2>
            <p className="text-xs text-slate-600 dark:text-slate-400">
              Higher bars are better. Scores drop when medicines are new to the computer.
            </p>
          </div>
          <div className="flex flex-wrap rounded-xl border border-slate-200 bg-slate-50 p-1 dark:border-slate-700 dark:bg-slate-800">
            {[
              { id: "AUPRC", label: "Finding serious pairs (AUPRC)" },
              { id: "AUROC", label: "Overall ranking ability (AUROC)" },
              { id: "recall_major", label: "Share of serious pairs caught (Recall)" },
            ].map((opt) => (
              <button
                key={opt.id}
                type="button"
                onClick={() => setMetricKey(opt.id)}
                className={`rounded-lg px-3 py-1 text-xs font-semibold transition ${
                  metricKey === opt.id
                    ? "bg-teal-700 text-white dark:bg-teal-600"
                    : "text-slate-700 hover:bg-slate-200/70 dark:text-slate-300 dark:hover:bg-slate-700"
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>
        </div>

        <div className="mt-4 h-80 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={barData} margin={{ top: 10, right: 16, left: 0, bottom: 32 }}>
              <CartesianGrid strokeDasharray="3 3" opacity={0.25} />
              <XAxis dataKey="name" angle={-15} textAnchor="end" interval={0} height={60} tick={{ fontSize: 11 }} />
              <YAxis domain={[0, 1]} tick={{ fontSize: 11 }} />
              <Tooltip />
              <Legend verticalAlign="top" height={32} />
              <ReferenceLine
                y={guessingLine}
                stroke="#64748B"
                strokeDasharray="6 4"
                label={{ value: guessingLabel, position: "insideTopRight", fontSize: 11, fill: "#475569" }}
              />
              <Bar dataKey="S0" name="Both medicines known" fill="#0F766E" radius={[4, 4, 0, 0]} />
              <Bar dataKey="S1" name="One medicine new" fill="#4F46E5" radius={[4, 4, 0, 0]} />
              <Bar dataKey="S2" name="Both medicines new" fill="#D97706" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
        <p className="text-[11px] text-slate-500 dark:text-slate-400">
          S0 Both medicines known · S1 One medicine new · S2 Both medicines new
        </p>
        <p className="mt-2 text-xs leading-relaxed text-slate-600 dark:text-slate-400">
          {metricKey === "AUROC"
            ? "The dashed line is pure guessing for ranking ability, about 0.50. Bars above that line are better than guessing."
            : "The dashed line is pure guessing, about 0.20. Bars above that line are better than guessing."}
        </p>
      </section>

      {/* Chart 2 & 3: Match with real rates + Saying Unknown */}
      <div className="grid gap-6 lg:grid-cols-2">
        <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <h2 className="text-lg font-semibold text-slate-900 dark:text-white">
            How close computer guesses are to real results
          </h2>
          <p className="text-xs text-slate-600 dark:text-slate-400">
            {EVIDENCE_COPY.reliabilitySubtitle}
          </p>
          <div className="mt-4 h-72 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={calData} margin={{ top: 10, right: 16, left: 0, bottom: 8 }}>
                <CartesianGrid strokeDasharray="3 3" opacity={0.25} />
                <XAxis dataKey="bin" tick={{ fontSize: 11 }} />
                <YAxis domain={[0, 1]} tick={{ fontSize: 11 }} />
                <Tooltip />
                <Legend />
                <Line type="monotone" dataKey="Ideal" name="Ideal match" stroke="#94A3B8" strokeDasharray="5 5" dot={false} />
                <Line type="monotone" dataKey="Before" name="Before adjustment" stroke="#D97706" strokeWidth={2} connectNulls />
                <Line type="monotone" dataKey="After" name="After adjustment" stroke="#0F766E" strokeWidth={2.5} connectNulls />
              </LineChart>
            </ResponsiveContainer>
          </div>
          <p className="mt-2 text-xs leading-relaxed text-slate-600 dark:text-slate-400">
            {typeof eceBefore === "number" && typeof eceAfter === "number" ? (
              <>
                Average error before adjustment: {eceBefore}. Average error after adjustment: {eceAfter}.
                {calibrationWorse && ` ${EVIDENCE_COPY.calibrationWorseNote}`}
              </>
            ) : (
              EVIDENCE_COPY.reliabilityFallbackCaption
            )}
          </p>
        </section>

        <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <h2 className="text-lg font-semibold text-slate-900 dark:text-white">
            Saying &ldquo;Unknown&rdquo; when unsure
          </h2>
          <p className="text-xs text-slate-600 dark:text-slate-400">
            How often the computer estimate is right when it skips the pairs it is least sure about.
          </p>
          <div className="mt-4 h-72 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={rcData} margin={{ top: 10, right: 16, left: 0, bottom: 8 }}>
                <CartesianGrid strokeDasharray="3 3" opacity={0.25} />
                <XAxis dataKey="coverage" tick={{ fontSize: 11 }} />
                <YAxis domain={[50, 100]} unit="%" tick={{ fontSize: 11 }} />
                <Tooltip />
                <Legend />
                <ReferenceLine
                  y={80}
                  stroke="#64748B"
                  strokeDasharray="6 4"
                  label={{
                    value: "Always answering 'not serious' gets about 80%",
                    position: "insideTopLeft",
                    fontSize: 11,
                    fill: "#475569",
                  }}
                />
                <Line type="monotone" dataKey="S0" name="Both medicines known" stroke="#0F766E" strokeWidth={2.2} />
                <Line type="monotone" dataKey="S1" name="One medicine new" stroke="#4F46E5" strokeWidth={2.2} />
                <Line type="monotone" dataKey="S2" name="Both medicines new" stroke="#D97706" strokeWidth={2.2} />
              </LineChart>
            </ResponsiveContainer>
          </div>
          <p className="text-[11px] text-slate-500 dark:text-slate-400">
            S0 Both medicines known · S1 One medicine new · S2 Both medicines new
          </p>
          <p className="mt-2 text-xs leading-relaxed text-slate-600 dark:text-slate-400">
            {EVIDENCE_COPY.riskCoverageCaption}
          </p>
        </section>
      </div>

      {/* Collapsed technical details for reviewers */}
      <section className="rounded-2xl border border-slate-200 bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <button
          type="button"
          aria-expanded={techOpen}
          onClick={() => setTechOpen((v) => !v)}
          className="flex w-full items-center justify-between px-6 py-4 text-left"
        >
          <span className="text-sm font-semibold text-slate-900 dark:text-white">
            Technical details (for reviewers)
          </span>
          {techOpen ? (
            <ChevronUp className="h-4 w-4 text-slate-500" aria-hidden="true" />
          ) : (
            <ChevronDown className="h-4 w-4 text-slate-500" aria-hidden="true" />
          )}
        </button>

        {techOpen && (
          <div className="space-y-4 border-t border-slate-200 p-6 dark:border-slate-800">
            <div className="space-y-1 text-xs text-slate-600 dark:text-slate-300">
              <p>
                <strong>Evaluation mode:</strong> {metrics.feature_mode || "Saved 3-seed metrics"}
              </p>
              {metrics.rdkit_blocked_notice && <p>{metrics.rdkit_blocked_notice}</p>}
              {metrics.calibration_details && (
                <p>
                  Probability adjustment ({metrics.calibration_details.method}): ECE{" "}
                  {metrics.calibration_details.ece_overall.before.toFixed(4)} →{" "}
                  {metrics.calibration_details.ece_overall.after.toFixed(4)}
                </p>
              )}
            </div>

            <div className="overflow-x-auto">
              <h3 className="text-sm font-semibold text-slate-900 dark:text-white">
                S0-to-S2 Score Summary (3-Seed Mean)
              </h3>
              <table className="mt-3 w-full border-collapse text-left text-xs sm:text-sm">
                <thead>
                  <tr className="border-b border-slate-200 text-slate-600 dark:border-slate-800 dark:text-slate-400">
                    <th className="py-2 pr-4 font-semibold">Model</th>
                    <th className="px-3 py-2 font-semibold">S0 AUPRC</th>
                    <th className="px-3 py-2 font-semibold">S1 AUPRC</th>
                    <th className="px-3 py-2 font-semibold">S2 AUPRC</th>
                    <th className="px-3 py-2 font-semibold">S0→S2 AUPRC Gap</th>
                    <th className="px-3 py-2 font-semibold">S0 AUROC</th>
                    <th className="px-3 py-2 font-semibold">S2 AUROC</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                  {metrics.models.map((m) => (
                    <tr key={m.name} className="hover:bg-slate-50/70 dark:hover:bg-slate-800/40">
                      <td className="py-2.5 pr-4 font-medium text-slate-900 dark:text-slate-100">
                        {m.name}
                      </td>
                      <td className="px-3 py-2.5 tabular-nums">{m.AUPRC[0]?.toFixed(3)}</td>
                      <td className="px-3 py-2.5 tabular-nums">{m.AUPRC[1]?.toFixed(3)}</td>
                      <td className="px-3 py-2.5 tabular-nums">{m.AUPRC[2]?.toFixed(3)}</td>
                      <td className="px-3 py-2.5 font-mono tabular-nums text-amber-700 dark:text-amber-300">
                        {m.s0_to_s2_auprc_gap !== undefined
                          ? `${m.s0_to_s2_auprc_gap >= 0 ? "-" : "+"}${Math.abs(m.s0_to_s2_auprc_gap).toFixed(3)}`
                          : (m.AUPRC[0] - m.AUPRC[2]).toFixed(3)}
                      </td>
                      <td className="px-3 py-2.5 tabular-nums">{m.AUROC[0]?.toFixed(3)}</td>
                      <td className="px-3 py-2.5 tabular-nums">{m.AUROC[2]?.toFixed(3)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </section>
    </div>
  );
}
