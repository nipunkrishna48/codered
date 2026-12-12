import React from "react";

export const Logo: React.FC<{ size?: "sm" | "md" | "lg" }> = ({ size = "md" }) => {
  const dim = size === "sm" ? "h-8 w-8" : size === "lg" ? "h-11 w-11" : "h-9 w-9";
  const wordmark = size === "lg" ? "text-xl" : size === "sm" ? "text-sm" : "text-base";

  return (
    <div className="flex items-center gap-3 select-none">
      <div className={`${dim} cv-logo-mark flex shrink-0 items-center justify-center rounded-[10px]`}>
        <svg
          viewBox="0 0 32 32"
          className="h-[72%] w-[72%]"
          fill="none"
          aria-hidden="true"
        >
          <path
            d="M5 11.5C8.5 6.5 12 7 16 13c4-6 7.5-6.5 11-1.5M16 13v12"
            stroke="var(--cv-violet)"
            strokeWidth="1.65"
            strokeLinecap="round"
          />
          <path
            d="M5 11.5 16 13l11-1.5"
            stroke="var(--cv-gold)"
            strokeWidth="1.1"
            strokeLinecap="round"
            opacity=".76"
          />
          <circle cx="5" cy="11.5" r="2.1" fill="var(--cv-gold)" />
          <circle cx="27" cy="11.5" r="2.1" fill="var(--cv-gold)" />
          <circle cx="16" cy="13" r="2.35" fill="var(--cv-ivory)" />
          <circle cx="16" cy="25" r="2.2" fill="var(--cv-violet)" />
        </svg>
      </div>
      <div className="flex min-w-0 flex-col leading-none">
        <span className={`font-semibold tracking-[0.16em] text-clavicule-ivory ${wordmark}`}>
          CLAVICULE
        </span>
        <span className="mt-1.5 text-[8px] font-mono uppercase tracking-[0.2em] text-clavicule-subtle">
          See the whole codebase
        </span>
      </div>
    </div>
  );
};
