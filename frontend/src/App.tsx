import React, { useEffect, useState } from "react";
import { BottomNav, ScreenTab } from "./components/BottomNav";
import { AppLanguage, TRANSLATIONS } from "./i18n";
import { Customers } from "./pages/Customers";
import { Summary } from "./pages/Summary";
import { Talk } from "./pages/Talk";
import { fetchSettings, updateSettings } from "./services/api";

export const App: React.FC = () => {
  const [activeTab, setActiveTab] = useState<ScreenTab>("talk");
  const [language, setLanguage] = useState<AppLanguage>(() => {
    const stored = typeof window !== "undefined" ? window.localStorage.getItem("bolta_lang") : null;
    return stored === "hi" || stored === "mr" || stored === "en" ? stored : "hi";
  });

  useEffect(() => {
    fetchSettings()
      .then((res) => {
        setLanguage(res.language);
        window.localStorage.setItem("bolta_lang", res.language);
      })
      .catch(() => {
        // Keep safe local default when backend is offline
      });
  }, []);

  const strings = TRANSLATIONS[language];

  function handleLanguageChange(nextLang: AppLanguage) {
    setLanguage(nextLang);
    window.localStorage.setItem("bolta_lang", nextLang);
    updateSettings(nextLang).catch(() => {
      // Non-blocking when offline
    });
  }

  return (
    <div className="min-h-screen bg-amber-50 pb-24 text-slate-950">
      <header className="border-b-2 border-slate-900 bg-slate-900 px-4 py-3 text-white">
        <div className="mx-auto flex max-w-md items-center justify-between gap-2">
          <div>
            <h1 className="text-2xl font-black tracking-tight text-amber-300">
              {strings.appName}
            </h1>
            <p className="text-xs font-semibold text-slate-200">
              {strings.tagline}
            </p>
          </div>
          <div className="flex gap-1" role="group" aria-label="Language">
            {(["hi", "mr", "en"] as AppLanguage[]).map((langCode) => (
              <button
                key={langCode}
                type="button"
                onClick={() => handleLanguageChange(langCode)}
                className={`min-h-[36px] min-w-[40px] rounded-lg px-2 text-sm font-extrabold uppercase ${
                  language === langCode
                    ? "bg-amber-300 text-slate-950"
                    : "bg-slate-800 text-white hover:bg-slate-700"
                }`}
              >
                {langCode}
              </button>
            ))}
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-md px-4 py-5">
        {activeTab === "talk" && <Talk language={language} strings={strings} />}
        {activeTab === "customers" && (
          <Customers language={language} strings={strings} />
        )}
        {activeTab === "summary" && (
          <Summary language={language} strings={strings} />
        )}
      </main>

      <BottomNav
        activeTab={activeTab}
        onSelect={setActiveTab}
        strings={strings}
      />
    </div>
  );
};

export default App;
