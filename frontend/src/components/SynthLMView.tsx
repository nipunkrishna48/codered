import React from "react";
import { BrainCircuit } from "lucide-react";

interface SynthLMViewProps {
  onOpenAiTutor: () => void;
}

export const SynthLMView: React.FC<SynthLMViewProps> = ({ onOpenAiTutor }) => (
  <div className="mx-auto max-w-5xl p-4 sm:p-6">
    <section className="cv-card space-y-5 p-5 sm:p-6" aria-labelledby="synthlm-title">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-lg border border-clavicule-gold/25 bg-clavicule-gold/10">
            <BrainCircuit className="h-5 w-5 text-clavicule-gold" aria-hidden="true" />
          </div>
          <div>
            <div className="cv-kicker text-[9px]">Planned model</div>
            <h2 id="synthlm-title" className="mt-1 text-lg font-semibold text-clavicule-ivory">
              SynthLM
            </h2>
          </div>
        </div>
        <span className="cv-badge">Integration pending</span>
      </div>

      <p className="max-w-3xl text-sm leading-relaxed text-clavicule-muted">
        SynthLM is CLAVICULE&apos;s planned integrated language model.
      </p>

      <div className="grid gap-3 sm:grid-cols-2">
        <article className="cv-panel p-4">
          <div className="cv-kicker text-[9px]">Training</div>
          <p className="mt-2 text-sm font-medium text-clavicule-ivory">
            Trained by Deepanshu.
          </p>
        </article>
        <article className="cv-panel p-4">
          <div className="cv-kicker text-[9px]">Integration</div>
          <p className="mt-2 text-sm font-medium text-clavicule-ivory">Pending</p>
          <p className="mt-1 text-xs leading-relaxed text-clavicule-muted">
            Deepanshu will implement the SynthLM integration.
          </p>
        </article>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3 border-t border-clavicule-line/50 pt-4">
        <p className="text-xs text-clavicule-muted">
          The existing AI Tutor remains available while SynthLM integration is pending.
        </p>
        <button
          type="button"
          onClick={onOpenAiTutor}
          className="cv-button cv-button-secondary min-h-9 text-xs"
        >
          Open existing AI Tutor
        </button>
      </div>
    </section>
  </div>
);
