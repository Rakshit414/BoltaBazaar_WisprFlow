import React from "react";
import { UIStrings } from "../i18n";

interface SummaryProps {
  strings: UIStrings;
}

export const Summary: React.FC<SummaryProps> = ({ strings }) => {
  const cards = [
    strings.dailySales,
    strings.cashCollected,
    strings.creditGiven,
    strings.totalPending,
  ];

  return (
    <div className="flex flex-col gap-4">
      <div className="flex items-center justify-between gap-2">
        <h2 className="text-2xl font-extrabold text-slate-950">
          {strings.summaryTitle}
        </h2>
        <span className="rounded-full bg-amber-200 px-3 py-1 text-xs font-extrabold text-slate-950">
          {strings.comingSoonLabel}
        </span>
      </div>

      <div className="rounded-2xl border-2 border-dashed border-amber-700 bg-amber-100/80 p-5 text-center">
        <p className="text-base font-bold text-slate-900">
          {strings.summaryEmpty}
        </p>
      </div>

      <div className="grid grid-cols-2 gap-3">
        {cards.map((label) => (
          <div
            key={label}
            className="rounded-2xl border-2 border-dashed border-slate-400 bg-white/80 p-4"
          >
            <p className="text-sm font-bold text-slate-700">{label}</p>
            <p className="mt-2 text-lg font-extrabold text-slate-500">
              {strings.comingSoonLabel}
            </p>
          </div>
        ))}
      </div>
    </div>
  );
};
