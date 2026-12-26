import {
  AlertOctagon,
  AlertTriangle,
  HelpCircle,
  Info,
  Sparkles,
} from "lucide-react";
import { SEVERITY_LABELS, STATUS_LABELS } from "../content/copy";

export function SeverityBadge({ severity }) {
  const styles = {
    Major: {
      cls: "bg-red-50 text-red-800 border-red-300 dark:bg-red-950/60 dark:text-red-200 dark:border-red-800",
      Icon: AlertOctagon,
      label: SEVERITY_LABELS.Major,
    },
    Moderate: {
      cls: "bg-amber-50 text-amber-800 border-amber-300 dark:bg-amber-950/60 dark:text-amber-200 dark:border-amber-800",
      Icon: AlertTriangle,
      label: SEVERITY_LABELS.Moderate,
    },
    Minor: {
      cls: "bg-blue-50 text-blue-800 border-blue-300 dark:bg-blue-950/60 dark:text-blue-200 dark:border-blue-800",
      Icon: Info,
      label: SEVERITY_LABELS.Minor,
    },
    Unknown: {
      cls: "bg-slate-100 text-slate-700 border-slate-300 dark:bg-slate-800 dark:text-slate-200 dark:border-slate-700",
      Icon: HelpCircle,
      label: SEVERITY_LABELS.Unknown,
    },
  };

  const cfg = styles[severity] || styles.Unknown;
  const Icon = cfg.Icon;

  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-semibold ${cfg.cls}`}
    >
      <Icon className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
      <span>{cfg.label}</span>
    </span>
  );
}

export function StatusBadge({ status }) {
  if (status === "known") {
    return (
      <span className="inline-flex items-center gap-1.5 rounded-full border border-teal-300 bg-teal-50 px-2.5 py-0.5 text-xs font-semibold text-teal-800 dark:border-teal-800 dark:bg-teal-950/60 dark:text-teal-200">
        <Info className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
        <span>{STATUS_LABELS.known}</span>
      </span>
    );
  }
  if (status === "hint") {
    return (
      <span className="inline-flex items-center gap-1.5 rounded-full border border-dashed border-purple-400 bg-purple-50 px-2.5 py-0.5 text-xs font-semibold text-purple-800 dark:border-purple-700 dark:bg-purple-950/60 dark:text-purple-200">
        <Sparkles className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
        <span>{STATUS_LABELS.hint}</span>
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1.5 rounded-full border border-slate-300 bg-slate-100 px-2.5 py-0.5 text-xs font-semibold text-slate-700 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200">
      <HelpCircle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
      <span>{STATUS_LABELS.unknown}</span>
    </span>
  );
}
