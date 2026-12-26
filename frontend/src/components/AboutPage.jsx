import { useState } from "react";
import { ChevronDown, ChevronUp } from "lucide-react";
import { ABOUT_COPY, DDINTER_ATTRIBUTION } from "../content/copy";

export default function AboutPage() {
  const [techOpen, setTechOpen] = useState(false);

  return (
    <div className="space-y-6">
      <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <h2 className="text-lg font-semibold text-slate-900 dark:text-white">
          What InterCheck does
        </h2>
        <div className="mt-3 space-y-2 text-sm leading-relaxed text-slate-700 dark:text-slate-300">
          {ABOUT_COPY.whatItDoes.map((sentence) => (
            <p key={sentence}>{sentence}</p>
          ))}
        </div>
      </section>

      <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <h2 className="text-lg font-semibold text-slate-900 dark:text-white">
          How to read your results
        </h2>
        <div className="mt-4 overflow-x-auto">
          <table className="w-full border-collapse text-left text-sm">
            <thead>
              <tr className="border-b border-slate-200 text-slate-600 dark:border-slate-700 dark:text-slate-400">
                <th className="py-2 pr-4 font-semibold">Rating</th>
                <th className="py-2 font-semibold">What it means</th>
              </tr>
            </thead>
            <tbody>
              {ABOUT_COPY.ratingsTable.map((row) => (
                <tr key={row.label} className="border-b border-slate-100 align-top dark:border-slate-800">
                  <th className="py-3 pr-4 font-semibold text-slate-900 dark:text-slate-100">
                    {row.label}
                  </th>
                  <td className="py-3 leading-relaxed text-slate-700 dark:text-slate-300">
                    {row.meaning}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="mt-3 text-sm leading-relaxed text-slate-600 dark:text-slate-400">
          {ABOUT_COPY.ratingsNote}
        </p>
        <p className="mt-1.5 text-xs leading-relaxed text-slate-500 dark:text-slate-400">
          {DDINTER_ATTRIBUTION}
        </p>
      </section>

      <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <h2 className="text-lg font-semibold text-slate-900 dark:text-white">
          Recorded vs not in our database vs unknown
        </h2>
        <div className="mt-3 space-y-3 text-sm leading-relaxed text-slate-700 dark:text-slate-300">
          {ABOUT_COPY.recordedVsNot.map((item) => (
            <p key={item.heading}>
              <span className="font-semibold text-slate-900 dark:text-slate-100">
                {item.heading}{" "}
              </span>
              {item.body}
            </p>
          ))}
        </div>
      </section>

      <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <h2 className="text-lg font-semibold text-slate-900 dark:text-white">
          Why only a rough guess for some pairs?
        </h2>
        <p className="mt-3 text-sm leading-relaxed text-slate-700 dark:text-slate-300">
          {ABOUT_COPY.whyRoughGuess}
        </p>
      </section>

      <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <h2 className="text-lg font-semibold text-slate-900 dark:text-white">
          Where the information comes from
        </h2>
        <ul className="mt-3 space-y-2 text-sm leading-relaxed text-slate-700 dark:text-slate-300">
          {ABOUT_COPY.sources.map((src) => (
            <li key={src}>{src}</li>
          ))}
        </ul>
      </section>

      <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <h2 className="text-lg font-semibold text-slate-900 dark:text-white">
          What this tool cannot do
        </h2>
        <ul className="mt-3 list-disc space-y-2 pl-5 text-sm leading-relaxed text-slate-700 dark:text-slate-300">
          {ABOUT_COPY.cannotDo.map((line) => (
            <li key={line}>{line}</li>
          ))}
        </ul>
      </section>

      <section className="rounded-2xl border border-slate-200 bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <button
          type="button"
          aria-expanded={techOpen}
          onClick={() => setTechOpen((v) => !v)}
          className="flex w-full items-center justify-between px-6 py-4 text-left"
        >
          <span className="text-sm font-semibold text-slate-900 dark:text-white">
            For technical readers
          </span>
          {techOpen ? (
            <ChevronUp className="h-4 w-4 text-slate-500" aria-hidden="true" />
          ) : (
            <ChevronDown className="h-4 w-4 text-slate-500" aria-hidden="true" />
          )}
        </button>
        {techOpen && (
          <ul className="space-y-2 border-t border-slate-200 px-6 py-4 text-xs leading-relaxed text-slate-600 dark:border-slate-800 dark:text-slate-300">
            {ABOUT_COPY.technicalDetails.map((item) => (
              <li key={item.text}>
                {item.label ? <strong>{item.label} </strong> : null}
                {item.text}
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
