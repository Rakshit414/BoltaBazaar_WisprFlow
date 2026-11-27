import React from "react";
import { UIStrings } from "../i18n";

interface SummaryProps {
  strings: UIStrings;
}

export const Summary: React.FC<SummaryProps> = ({ strings }) => {
  const cards = [
    { label: strings.dailySales, value: "₹0" },
    { label: strings.cashCollected, value: "₹0" },
    { label: strings.creditGiven, value: "₹0" },
    { label: strings.totalPending, value: "₹0" },
  ];

  return (
    <div className="flex flex-col gap-4">
      <h2 className="text-2xl font-extrabold text-slate-950">
        {strings.summaryTitle}
      </h2>
      <div className="grid grid-cols-2 gap-3">
        {cards.map((card) => (
          <div
            key={card.label}
            className="rounded-2xl border-2 border-slate-900 bg-white p-4 shadow-sm"
          >
            <p className="text-sm font-bold text-slate-700">{card.label}</p>
            <p className="mt-1 text-3xl font-black text-slate-950">{card.value}</p>
          </div>
        ))}
      </div>
      <div className="rounded-2xl border-2 border-dashed border-slate-400 bg-white p-5 text-center">
        <p className="text-base font-semibold text-slate-800">
          {strings.summaryEmpty}
        </p>
      </div>
    </div>
  );
};
