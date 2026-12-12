import React from "react";

export const Logo: React.FC<{ size?: "sm" | "md" | "lg" }> = ({ size = "md" }) => {
  const dim = size === "sm" ? "h-10 w-10" : size === "lg" ? "h-14 w-14" : "h-12 w-12";
  const wordmark = size === "lg" ? "text-xl" : size === "sm" ? "text-sm" : "text-base";

  return (
    <div className="flex items-center gap-3 select-none">
      <div className={`${dim} flex shrink-0 items-center justify-center`}>
        <img
          src={`${import.meta.env.BASE_URL}logo-owl.png`}
          alt=""
          aria-hidden="true"
          draggable={false}
          className="h-full w-full object-contain drop-shadow-[0_4px_14px_rgba(128,82,165,0.45)]"
        />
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
