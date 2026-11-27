export type AppLanguage = "hi" | "mr" | "en";

export interface UIStrings {
  appName: string;
  tagline: string;
  navTalk: string;
  navCustomers: string;
  navSummary: string;
  tapToSpeak: string;
  listening: string;
  processing: string;
  tapToStop: string;
  youSaid: string;
  draftTitle: string;
  sahiHai: string;
  galatHai: string;
  creditLabel: string;
  paymentLabel: string;
  cashSaleLabel: string;
  fallbackHeader: string;
  micUnsupported: string;
  micPermissionDenied: string;
  networkError: string;
  tryAgain: string;
  customersTitle: string;
  customersEmpty: string;
  summaryTitle: string;
  summaryEmpty: string;
  dailySales: string;
  cashCollected: string;
  creditGiven: string;
  totalPending: string;
  parserLocalBadge: string;
  parserLlmBadge: string;
  day1ConfirmNote: string;
  draftCleared: string;
}

export const TRANSLATIONS: Record<AppLanguage, UIStrings> = {
  hi: {
    appName: "बोलता बाज़ार",
    tagline: "बोलकर खाता चलाएं",
    navTalk: "बोलें",
    navCustomers: "ग्राहक",
    navSummary: "हिसाब",
    tapToSpeak: "बोलने के लिए दबाएं",
    listening: "सुन रहे हैं...",
    processing: "समझ रहे हैं...",
    tapToStop: "रोकने के लिए दबाएं",
    youSaid: "आपने कहा:",
    draftTitle: "जांचें (कच्चा पर्चा)",
    sahiHai: "सही है",
    galatHai: "गलत है",
    creditLabel: "उधार दिया",
    paymentLabel: "जमा मिला",
    cashSaleLabel: "नकद बिक्री",
    fallbackHeader: "डेमो वाक्य (अगर माइक उपलब्ध न हो)",
    micUnsupported: "इस ब्राउज़र में माइक उपलब्ध नहीं है। नीचे डेमो वाक्य या कीबोर्ड डिक्टेशन का उपयोग करें।",
    micPermissionDenied: "माइक की अनुमति नहीं मिली। कृपया ब्राउज़र में माइक चालू करें या डेमो वाक्य आज़माएं।",
    networkError: "सर्वर से संपर्क नहीं हो पाया। आपका वाक्य सुरक्षित है, कृपया फिर कोशिश करें।",
    tryAgain: "फिर से कोशिश करें",
    customersTitle: "ग्राहक खाता",
    customersEmpty: "Day 1 नींव तैयार है। ग्राहक सूची और बकाया हिसाब Day 2–3 में जुड़ेंगे।",
    summaryTitle: "आज का हिसाब",
    summaryEmpty: "Day 1 नींव तैयार है। लाइव आंकड़े Day 2–4 में जुड़ेंगे।",
    dailySales: "कुल बिक्री",
    cashCollected: "नकद आया",
    creditGiven: "उधार दिया",
    totalPending: "कुल बकाया",
    parserLocalBadge: "लोकल मोड (बिना API Key)",
    parserLlmBadge: "AI मोड",
    day1ConfirmNote: "पर्चा सही जांचा गया। पक्का सेव करना Day 2 में चालू होगा।",
    draftCleared: "पर्चा हटा दिया गया। फिर से बोलें।",
  },
  mr: {
    appName: "बोलता बाजार",
    tagline: "बोलून खाते चालवा",
    navTalk: "बोला",
    navCustomers: "ग्राहक",
    navSummary: "हिशोब",
    tapToSpeak: "बोलण्यासाठी दाबा",
    listening: "ऐकत आहे...",
    processing: "समजून घेत आहे...",
    tapToStop: "थांबवण्यासाठी दाबा",
    youSaid: "तुम्ही म्हणालात:",
    draftTitle: "तपासा (तात्पुरती नोंद)",
    sahiHai: "बरोबर आहे",
    galatHai: "चूक आहे",
    creditLabel: "उधार दिले",
    paymentLabel: "जमा झाले",
    cashSaleLabel: "रोख विक्री",
    fallbackHeader: "डेमो वाक्ये (माइक नसल्यास पर्याय)",
    micUnsupported: "या ब्राउझरमध्ये माइक उपलब्ध नाही. खालील डेमो वाक्ये वापरा.",
    micPermissionDenied: "माइकची परवानगी नाकारली आहे. कृपया माइक सुरू करा किंवा डेमो वाक्य वापरा.",
    networkError: "सर्व्हरशी संपर्क होऊ शकला नाही. कृपया पुन्हा प्रयत्न करा.",
    tryAgain: "पुन्हा प्रयत्न करा",
    customersTitle: "ग्राहक खाते",
    customersEmpty: "Day 1 पाया तयार आहे. ग्राहक यादी Day 2–3 मध्ये जोडली जाईल.",
    summaryTitle: "आजचा हिशोब",
    summaryEmpty: "Day 1 पाया तयार आहे. थेट आकडेवारी Day 2–4 मध्ये दिसेल.",
    dailySales: "एकूण विक्री",
    cashCollected: "रोख जमा",
    creditGiven: "उधार दिले",
    totalPending: "एकूण बाकी",
    parserLocalBadge: "लोकल मोड (API Key शिवाय)",
    parserLlmBadge: "AI मोड",
    day1ConfirmNote: "नोंद तपासली. कायमस्वरूपी सेव्ह Day 2 मध्ये सुरू होईल.",
    draftCleared: "तात्पुरती नोंद रद्द केली. पुन्हा बोला.",
  },
  en: {
    appName: "Bolta Bazaar",
    tagline: "Run your khata by talking",
    navTalk: "Talk",
    navCustomers: "Customers",
    navSummary: "Summary",
    tapToSpeak: "Tap to Speak",
    listening: "Listening...",
    processing: "Understanding...",
    tapToStop: "Tap to Stop",
    youSaid: "You said:",
    draftTitle: "Check Draft Entry",
    sahiHai: "Sahi Hai",
    galatHai: "Galat Hai",
    creditLabel: "Credit Given (Udhaar)",
    paymentLabel: "Payment Received",
    cashSaleLabel: "Cash Sale",
    fallbackHeader: "Demo Fallback Phrases (when mic is unavailable)",
    micUnsupported: "Browser microphone speech recognition is unavailable here. Use the demo fallback phrases below.",
    micPermissionDenied: "Microphone permission was denied. Enable mic access or try a demo fallback phrase.",
    networkError: "Could not reach the server. Your transcript is preserved—please retry.",
    tryAgain: "Try Again",
    customersTitle: "Customer Ledger",
    customersEmpty: "Day 1 foundation ready. Customer balances & history will connect in Day 2–3.",
    summaryTitle: "Today's Summary",
    summaryEmpty: "Day 1 foundation ready. Live daily totals will connect in Day 2–4.",
    dailySales: "Daily Sales",
    cashCollected: "Cash Collected",
    creditGiven: "Credit Given",
    totalPending: "Total Pending",
    parserLocalBadge: "Local Fallback Mode (No API Key)",
    parserLlmBadge: "AI Mode",
    day1ConfirmNote: "Draft verified. Permanent ledger saving activates on Day 2.",
    draftCleared: "Draft discarded. Speak again whenever ready.",
  },
};
