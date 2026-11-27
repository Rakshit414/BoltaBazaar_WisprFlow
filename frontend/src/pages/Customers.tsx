import React from "react";
import { UIStrings } from "../i18n";

interface CustomersProps {
  strings: UIStrings;
}

export const Customers: React.FC<CustomersProps> = ({ strings }) => {
  return (
    <div className="flex flex-col gap-4">
      <h2 className="text-2xl font-extrabold text-slate-950">
        {strings.customersTitle}
      </h2>
      <div className="rounded-2xl border-2 border-dashed border-slate-400 bg-white p-6 text-center">
        <p className="text-lg font-semibold text-slate-800">
          {strings.customersEmpty}
        </p>
      </div>
    </div>
  );
};
