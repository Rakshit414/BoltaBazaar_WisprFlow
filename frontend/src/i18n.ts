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
  saving: string;
  tapToStop: string;
  youSaid: string;
  draftTitle: string;
  sahiHai: string;
  galatHai: string;
  voiceConfirmPrompt: string;
  voiceConfirmListening: string;
  chooseCustomerTitle: string;
  chooseTargetTitle: string;
  replacingEntryLabel: string;
  updatedBalanceLabel: string;
  creditLabel: string;
  paymentLabel: string;
  cashSaleLabel: string;
  mixedLabel: string;
  correctionLabel: string;
  undoLabel: string;
  balanceQueryLabel: string;
  fallbackHeader: string;
  micUnsupported: string;
  micPermissionDenied: string;
  noSpeechError: string;
  speechNetworkError: string;
  recognitionTimeoutError: string;
  networkError: string;
  clarificationHint: string;
  directionCreditBtn: string;
  directionPaymentBtn: string;
  micCheckBtn: string;
  micCheckTitle: string;
  micCheckSubtitle: string;
  micCheckDisclaimer: string;
  micCheckStartBtn: string;
  micCheckSkipBtn: string;
  micCheckCloseBtn: string;
  micCheckRetryBtn: string;
  micCheckSamplePrompt: string;
  micCheckSampleSentence: string;
  micCheckMeasuringNoise: string;
  micCheckListeningSample: string;
  micCheckLevelLabel: string;
  micCheckHeardLabel: string;
  micStatusWorking: string;
  micStatusQuiet: string;
  micStatusNoisy: string;
  micChromeHelpTitle: string;
  micChromeHelpSteps: string;
  tryAgain: string;
  customersTitle: string;
  customersEmpty: string;
  searchPlaceholder: string;
  voiceSearch: string;
  backToCustomers: string;
  historyTitle: string;
  activeBadge: string;
  correctedBadge: string;
  voidedBadge: string;
  transcriptLabel: string;
  noHistoryYet: string;
  summaryTitle: string;
  summaryEmpty: string;
  comingSoonLabel: string;
  dailySales: string;
  cashCollected: string;
  creditGiven: string;
  totalPending: string;
  transactionsTodayLabel: string;
  activeCustomersLabel: string;
  speakSummaryLabel: string;
  refreshLabel: string;
  loadingLabel: string;
  sendReminderLabel: string;
  reminderPreviewTitle: string;
  openWhatsAppLabel: string;
  phonePlaceholder: string;
  savePhoneLabel: string;
  parserLocalBadge: string;
  parserLlmBadge: string;
  draftCleared: string;
  savedTitle: string;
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
    saving: "सेव हो रहा है...",
    tapToStop: "रोकने के लिए दबाएं",
    youSaid: "आपने कहा:",
    draftTitle: "जांचें (कच्चा पर्चा)",
    sahiHai: "सही है",
    galatHai: "गलत है",
    voiceConfirmPrompt: "बोलें: 'हाँ' या 'नहीं'",
    voiceConfirmListening: "'हाँ' या 'नहीं' सुन रहे हैं...",
    chooseCustomerTitle: "सही ग्राहक चुनें",
    chooseTargetTitle: "सही एंट्री चुनें",
    replacingEntryLabel: "पिछली एंट्री:",
    updatedBalanceLabel: "नया बकाया:",
    creditLabel: "उधार दिया",
    paymentLabel: "जमा मिला",
    cashSaleLabel: "नकद बिक्री",
    mixedLabel: "उधार + जमा",
    correctionLabel: "सुधार (बदलें)",
    undoLabel: "पिछला हटाएं",
    balanceQueryLabel: "बाकी हिसाब",
    fallbackHeader: "डेमो वाक्य (अगर माइक उपलब्ध न हो)",
    micUnsupported: "इस ब्राउज़र में माइक उपलब्ध नहीं है। नीचे डेमो वाक्य या कीबोर्ड डिक्टेशन का उपयोग करें।",
    micPermissionDenied: "माइक की अनुमति नहीं मिली। कृपया ब्राउज़र में माइक चालू करें या डेमो वाक्य आज़माएं।",
    noSpeechError: "आवाज़ सुनाई नहीं दी। माइक दबाकर फिर से बोलें।",
    speechNetworkError: "ब्राउज़र की आवाज़ पहचान सेवा में नेटवर्क समस्या आई। कृपया फिर से बोलें।",
    recognitionTimeoutError: "बोलने का समय पूरा हुआ। माइक दबाकर फिर से बोलें।",
    networkError: "सर्वर से संपर्क नहीं हो पाया। आपका वाक्य सुरक्षित है, कृपया फिर कोशिश करें।",
    clarificationHint: "जवाब बोलने के लिए माइक दबाएं (या रद्द करने के लिए 'गलत है' दबाएं)।",
    directionCreditBtn: "उधार दिया (Credit)",
    directionPaymentBtn: "जमा मिला (Payment)",
    micCheckBtn: "माइक जांच",
    micCheckTitle: "माइक जांच (वैकल्पिक)",
    micCheckSubtitle: "जांचें कि आपका माइक और दुकान का माहौल साफ़ आवाज़ पकड़ रहे हैं या नहीं।",
    micCheckDisclaimer: "यह केवल माइक इनपुट और शोर की जांच है; यह ब्राउज़र के क्लाउड स्पीच इंजन को कैलिब्रेट नहीं करता।",
    micCheckStartBtn: "माइक जांच शुरू करें",
    micCheckSkipBtn: "अभी छोड़ें",
    micCheckCloseBtn: "जारी रखें",
    micCheckRetryBtn: "फिर से जांचें",
    micCheckSamplePrompt: "अब यह वाक्य बोलकर देखें:",
    micCheckSampleSentence: "रमेश को 250 दिए",
    micCheckMeasuringNoise: "आसपास के शोर की जांच हो रही है (2 सेकंड शांत रहें)...",
    micCheckListeningSample: "सुन रहे हैं... ऊपर लिखा वाक्य बोलें",
    micCheckLevelLabel: "माइक इनपुट स्तर:",
    micCheckHeardLabel: "पहचाना गया वाक्य:",
    micStatusWorking: "Microphone working.",
    micStatusQuiet: "Microphone input too quiet.",
    micStatusNoisy: "Background noise appears high.",
    micChromeHelpTitle: "Chrome में माइक की अनुमति कैसे दें:",
    micChromeHelpSteps: "URL के बाईं ओर लॉक/सेटिंग आइकन दबाएं → Microphone को 'Allow' करें → पेज रीलोड करें।",
    tryAgain: "फिर से कोशिश करें",
    customersTitle: "ग्राहक खाता",
    customersEmpty: "अभी कोई ग्राहक दर्ज नहीं है। 'बोलें' स्क्रीन से पहला उधार या जमा बोलें।",
    searchPlaceholder: "ग्राहक खोजें...",
    voiceSearch: "बोलकर खोजें",
    backToCustomers: "← सभी ग्राहक",
    historyTitle: "लेन-देन इतिहास",
    activeBadge: "चालू",
    correctedBadge: "सुधारा गया",
    voidedBadge: "हटाया गया",
    transcriptLabel: "बोला गया:",
    noHistoryYet: "अभी कोई लेन-देन नहीं है।",
    summaryTitle: "आज का हिसाब",
    summaryEmpty: "आज अभी तक कोई लेन-देन दर्ज नहीं हुआ है।",
    comingSoonLabel: "जल्द आ रहा है",
    dailySales: "कुल बिक्री",
    cashCollected: "आज जमा मिला",
    creditGiven: "आज उधार दिया",
    totalPending: "कुल बकाया",
    transactionsTodayLabel: "आज के लेन-देन",
    activeCustomersLabel: "सक्रिय ग्राहक",
    speakSummaryLabel: "बोलकर सुनें",
    refreshLabel: "ताज़ा करें",
    loadingLabel: "लोड हो रहा है...",
    sendReminderLabel: "व्हाट्सएप याद दिलाएं",
    reminderPreviewTitle: "मैसेज जांचें (भेजने से पहले)",
    openWhatsAppLabel: "व्हाट्सएप खोलें व भेजें",
    phonePlaceholder: "10 अंकों का मोबाइल नंबर",
    savePhoneLabel: "नंबर सेव करें",
    parserLocalBadge: "लोकल मोड (बिना API Key)",
    parserLlmBadge: "AI मोड",
    draftCleared: "पर्चा हटा दिया गया। सुधारने के लिए फिर से बोलें।",
    savedTitle: "खाते में दर्ज हो गया",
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
    saving: "सेव्ह होत आहे...",
    tapToStop: "थांबवण्यासाठी दाबा",
    youSaid: "तुम्ही म्हणालात:",
    draftTitle: "तपासा (तात्पुरती नोंद)",
    sahiHai: "बरोबर आहे",
    galatHai: "चूक आहे",
    voiceConfirmPrompt: "बोला: 'हो' किंवा 'नाही'",
    voiceConfirmListening: "'हो' किंवा 'नाही' ऐकत आहे...",
    chooseCustomerTitle: "योग्य ग्राहक निवडा",
    chooseTargetTitle: "योग्य नोंद निवडा",
    replacingEntryLabel: "मागील नोंद:",
    updatedBalanceLabel: "नवीन बाकी:",
    creditLabel: "उधार दिले",
    paymentLabel: "जमा झाले",
    cashSaleLabel: "रोख विक्री",
    mixedLabel: "उधार + जमा",
    correctionLabel: "दुरुस्ती",
    undoLabel: "मागील रद्द करा",
    balanceQueryLabel: "बाकी हिशोब",
    fallbackHeader: "डेमो वाक्ये (माइक नसल्यास पर्याय)",
    micUnsupported: "या ब्राउझरमध्ये माइक उपलब्ध नाही. खालील डेमो वाक्ये वापरा.",
    micPermissionDenied: "माइकची परवानगी नाकारली आहे. कृपया माइक सुरू करा किंवा डेमो वाक्य वापरा.",
    noSpeechError: "आवाज ऐकू आला नाही. माइक दाबून पुन्हा बोला.",
    speechNetworkError: "ब्राउझरच्या आवाज ओळख सेवेत नेटवर्क अडचण आली. कृपया पुन्हा बोला.",
    recognitionTimeoutError: "बोलण्याची वेळ संपली. माइक दाबून पुन्हा बोला.",
    networkError: "सर्व्हरशी संपर्क होऊ शकला नाही. कृपया पुन्हा प्रयत्न करा.",
    clarificationHint: "उत्तर बोलण्यासाठी माइक दाबा (किंवा रद्द करण्यासाठी 'चूक आहे' दाबा).",
    directionCreditBtn: "उधार दिले (Credit)",
    directionPaymentBtn: "जमा झाले (Payment)",
    micCheckBtn: "माइक तपासणी",
    micCheckTitle: "माइक तपासणी (पर्यायी)",
    micCheckSubtitle: "तुमचा माइक आणि दुकानातील आवाज स्पष्ट ऐकू येतो का ते तपासा.",
    micCheckDisclaimer: "ही फक्त माइक इनपुट आणि सभोवतालच्या आवाजाची तपासणी आहे; ती क्लाउड स्पीच इंजिन कॅलिब्रेट करत नाही.",
    micCheckStartBtn: "माइक तपासणी सुरू करा",
    micCheckSkipBtn: "सध्या वगळा",
    micCheckCloseBtn: "पुढे जा",
    micCheckRetryBtn: "पुन्हा तपासा",
    micCheckSamplePrompt: "आता हे वाक्य बोलून पहा:",
    micCheckSampleSentence: "रमेश ला 250 दिले",
    micCheckMeasuringNoise: "सभोवतालच्या आवाजाची तपासणी सुरू आहे (2 सेकंद शांत रहा)...",
    micCheckListeningSample: "ऐकत आहे... वरील वाक्य बोला",
    micCheckLevelLabel: "माइक इनपुट पातळी:",
    micCheckHeardLabel: "ओळखलेले वाक्य:",
    micStatusWorking: "Microphone working.",
    micStatusQuiet: "Microphone input too quiet.",
    micStatusNoisy: "Background noise appears high.",
    micChromeHelpTitle: "Chrome मध्ये माइक परवानगी कशी द्यावी:",
    micChromeHelpSteps: "URL च्या डावीकडे लॉक/सेटिंग आयकॉन दाबा → Microphone 'Allow' करा → पेज रीलोड करा.",
    tryAgain: "पुन्हा प्रयत्न करा",
    customersTitle: "ग्राहक खाते",
    customersEmpty: "अद्याप कोणताही ग्राहक नोंदवलेला नाही. 'बोला' स्क्रीनवरून पहिली नोंद करा.",
    searchPlaceholder: "ग्राहक शोधा...",
    voiceSearch: "बोलून शोधा",
    backToCustomers: "← सर्व ग्राहक",
    historyTitle: "व्यवहार इतिहास",
    activeBadge: "सक्रिय",
    correctedBadge: "दुरुस्त केले",
    voidedBadge: "रद्द केले",
    transcriptLabel: "बोललेले:",
    noHistoryYet: "अद्याप व्यवहार नाहीत.",
    summaryTitle: "आजचा हिशोब",
    summaryEmpty: "आज अद्याप कोणताही व्यवहार नोंदवलेला नाही.",
    comingSoonLabel: "लवकरच येत आहे",
    dailySales: "एकूण विक्री",
    cashCollected: "आज जमा झाले",
    creditGiven: "आज उधार दिले",
    totalPending: "एकूण बाकी",
    transactionsTodayLabel: "आजचे व्यवहार",
    activeCustomersLabel: "सक्रिय ग्राहक",
    speakSummaryLabel: "ऐका",
    refreshLabel: "रिफ्रेश करा",
    loadingLabel: "लोड होत आहे...",
    sendReminderLabel: "व्हॉट्सॲप आठवण पाठवा",
    reminderPreviewTitle: "संदेश तपासा",
    openWhatsAppLabel: "व्हॉट्सॲप उघडा आणि पाठवा",
    phonePlaceholder: "10 अंकी मोबाइल नंबर",
    savePhoneLabel: "नंबर सेव्ह करा",
    parserLocalBadge: "लोकल मोड (API Key शिवाय)",
    parserLlmBadge: "AI मोड",
    draftCleared: "तात्पुरती नोंद रद्द केली. पुन्हा बोला.",
    savedTitle: "खात्यात नोंद झाले",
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
    saving: "Saving...",
    tapToStop: "Tap to Stop",
    youSaid: "You said:",
    draftTitle: "Check Draft Entry",
    sahiHai: "Sahi Hai",
    galatHai: "Galat Hai",
    voiceConfirmPrompt: "Say 'Haan' or 'Nahi'",
    voiceConfirmListening: "Listening for 'Haan' or 'Nahi'...",
    chooseCustomerTitle: "Select the Right Customer",
    chooseTargetTitle: "Select the Transaction to Update",
    replacingEntryLabel: "Previous entry:",
    updatedBalanceLabel: "Updated balance:",
    creditLabel: "Credit Given (Udhaar)",
    paymentLabel: "Payment Received",
    cashSaleLabel: "Cash Sale",
    mixedLabel: "Credit + Payment",
    correctionLabel: "Correction",
    undoLabel: "Undo Last Entry",
    balanceQueryLabel: "Balance Check",
    fallbackHeader: "Demo Fallback Phrases (when mic is unavailable)",
    micUnsupported: "Browser microphone speech recognition is unavailable here. Use the demo fallback phrases below.",
    micPermissionDenied: "Microphone permission was denied. Enable mic access or try a demo fallback phrase.",
    noSpeechError: "Didn't hear that clearly. Tap the mic and speak again.",
    speechNetworkError: "Browser speech service hit a network error. Please try speaking again.",
    recognitionTimeoutError: "Listening timed out. Tap the mic and speak again.",
    networkError: "Could not reach the server. Your transcript is preserved—please retry.",
    clarificationHint: "Tap the mic to answer, or tap Galat Hai to cancel.",
    directionCreditBtn: "I Gave Credit (Udhaar)",
    directionPaymentBtn: "Customer Paid Me",
    micCheckBtn: "Mic Check",
    micCheckTitle: "Microphone Check (Optional)",
    micCheckSubtitle: "Check microphone access, input level, and shop background noise.",
    micCheckDisclaimer: "This is only an input and environment check; it does not calibrate the browser's cloud speech-recognition engine.",
    micCheckStartBtn: "Start Mic Check",
    micCheckSkipBtn: "Skip for now",
    micCheckCloseBtn: "Continue",
    micCheckRetryBtn: "Retry Check",
    micCheckSamplePrompt: "Now speak this sample sentence:",
    micCheckSampleSentence: "Ramesh ko 250 diye",
    micCheckMeasuringNoise: "Checking ambient noise (stay quiet for ~2s)...",
    micCheckListeningSample: "Listening... speak the sample sentence above",
    micCheckLevelLabel: "Mic input level:",
    micCheckHeardLabel: "Recognized transcript:",
    micStatusWorking: "Microphone working.",
    micStatusQuiet: "Microphone input too quiet.",
    micStatusNoisy: "Background noise appears high.",
    micChromeHelpTitle: "How to allow microphone in Chrome:",
    micChromeHelpSteps: "Click the tune/lock icon left of the address bar → Set Microphone to Allow → Reload the page.",
    tryAgain: "Try Again",
    customersTitle: "Customer Ledger",
    customersEmpty: "No customers recorded yet. Speak your first transaction on the Talk screen.",
    searchPlaceholder: "Search customer...",
    voiceSearch: "Voice Search",
    backToCustomers: "← All Customers",
    historyTitle: "Transaction History",
    activeBadge: "Active",
    correctedBadge: "Corrected",
    voidedBadge: "Voided",
    transcriptLabel: "Transcript:",
    noHistoryYet: "No transactions yet.",
    summaryTitle: "Today's Summary",
    summaryEmpty: "No transactions recorded yet for this date.",
    comingSoonLabel: "Coming Soon",
    dailySales: "Daily Sales",
    cashCollected: "Payments Received Today",
    creditGiven: "Credit Given Today",
    totalPending: "Total Outstanding",
    transactionsTodayLabel: "Transactions Today",
    activeCustomersLabel: "Active Customers",
    speakSummaryLabel: "Speak Summary",
    refreshLabel: "Refresh",
    loadingLabel: "Loading...",
    sendReminderLabel: "WhatsApp Reminder",
    reminderPreviewTitle: "Review Reminder Message",
    openWhatsAppLabel: "Open WhatsApp to Send",
    phonePlaceholder: "10-digit mobile number",
    savePhoneLabel: "Save Number",
    parserLocalBadge: "Local Fallback Mode (No API Key)",
    parserLlmBadge: "AI Mode",
    draftCleared: "Draft discarded. Speak again to correct or record a new entry.",
    savedTitle: "Saved to Khata",
  },
};
