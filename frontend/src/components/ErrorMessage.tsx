import React from "react";

interface ErrorMessageProps {
  message: string;
  retryLabel?: string;
  onRetry?: () => void;
}

export const ErrorMessage: React.FC<ErrorMessageProps> = ({
  message,
  retryLabel,
  onRetry,
}) => {
  return (
    <div
      role="alert"
      className="w-full rounded-2xl border-2 border-red-800 bg-red-50 p-4 text-red-950"
    >
      <p className="text-lg font-bold">{message}</p>
      {onRetry && retryLabel && (
        <button
          type="button"
          onClick={onRetry}
          className="mt-3 min-h-[48px] w-full rounded-xl bg-red-700 px-4 py-2 text-lg font-extrabold text-white hover:bg-red-800"
        >
          {retryLabel}
        </button>
      )}
    </div>
  );
};
