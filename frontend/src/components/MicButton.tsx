import React from "react";

interface MicButtonProps {
  isListening: boolean;
  isProcessing: boolean;
  label: string;
  onClick: () => void;
}

export const MicButton: React.FC<MicButtonProps> = ({
  isListening,
  isProcessing,
  label,
  onClick,
}) => {
  return (
    <div className="flex flex-col items-center gap-3">
      <button
        type="button"
        onClick={onClick}
        disabled={isProcessing}
        aria-label={label}
        className={`relative flex h-36 w-36 items-center justify-center rounded-full border-4 shadow-xl transition-transform active:scale-95 focus:outline-none focus:ring-4 ${
          isListening
            ? "animate-pulse border-red-700 bg-red-600 text-white focus:ring-red-300"
            : isProcessing
              ? "border-amber-700 bg-amber-500 text-slate-950 focus:ring-amber-300"
              : "border-emerald-800 bg-emerald-600 text-white hover:bg-emerald-700 focus:ring-emerald-300"
        }`}
      >
        <svg
          xmlns="http://www.w3.org/2000/svg"
          viewBox="0 0 24 24"
          fill="currentColor"
          className="h-16 w-16"
          aria-hidden="true"
        >
          <path d="M12 14a3 3 0 0 0 3-3V6a3 3 0 1 0-6 0v5a3 3 0 0 0 3 3Zm5-3a1 1 0 1 1 2 0 7 7 0 0 1-6 6.93V20h3a1 1 0 1 1 0 2H8a1 1 0 1 1 0-2h3v-2.07A7 7 0 0 1 5 11a1 1 0 1 1 2 0 5 5 0 0 0 10 0Z" />
        </svg>
      </button>

      {isListening && (
        <div className="flex h-6 items-center gap-1.5" aria-hidden="true">
          <span className="h-3 w-1.5 animate-bounce rounded-full bg-red-600" />
          <span className="h-6 w-1.5 animate-bounce rounded-full bg-red-600 [animation-delay:0.1s]" />
          <span className="h-4 w-1.5 animate-bounce rounded-full bg-red-600 [animation-delay:0.2s]" />
          <span className="h-6 w-1.5 animate-bounce rounded-full bg-red-600 [animation-delay:0.3s]" />
          <span className="h-3 w-1.5 animate-bounce rounded-full bg-red-600 [animation-delay:0.4s]" />
        </div>
      )}

      <span className="text-xl font-bold text-slate-950">{label}</span>
    </div>
  );
};
