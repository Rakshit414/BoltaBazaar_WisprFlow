import React from "react";
import { UIStrings } from "../i18n";

export type ScreenTab = "talk" | "customers" | "summary";

interface BottomNavProps {
  activeTab: ScreenTab;
  onSelect: (tab: ScreenTab) => void;
  strings: UIStrings;
}

export const BottomNav: React.FC<BottomNavProps> = ({
  activeTab,
  onSelect,
  strings,
}) => {
  const tabs: { id: ScreenTab; label: string; icon: string }[] = [
    { id: "talk", label: strings.navTalk, icon: "🎙️" },
    { id: "customers", label: strings.navCustomers, icon: "📒" },
    { id: "summary", label: strings.navSummary, icon: "📊" },
  ];

  return (
    <nav
      aria-label="Primary navigation"
      className="fixed bottom-0 left-0 right-0 z-20 border-t-2 border-slate-900 bg-white"
    >
      <div className="mx-auto grid max-w-md grid-cols-3">
        {tabs.map((tab) => {
          const isActive = activeTab === tab.id;
          return (
            <button
              key={tab.id}
              type="button"
              onClick={() => onSelect(tab.id)}
              className={`flex min-h-[64px] flex-col items-center justify-center gap-0.5 px-2 py-2 text-base font-bold transition-colors ${
                isActive
                  ? "bg-slate-900 text-amber-300"
                  : "bg-white text-slate-900 hover:bg-amber-50"
              }`}
            >
              <span className="text-xl" aria-hidden="true">
                {tab.icon}
              </span>
              <span>{tab.label}</span>
            </button>
          );
        })}
      </div>
    </nav>
  );
};
