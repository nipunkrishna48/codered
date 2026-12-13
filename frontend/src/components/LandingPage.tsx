import React, { useEffect, useRef, useState } from "react";
import { motion, useInView, useReducedMotion, useScroll, useSpring, useTransform, useVelocity, type MotionValue } from "framer-motion";
import {
  ArrowDown,
  ArrowRight,
  Code2,
  Crown,
  Eye,
  Gem,
  Layers,
  Play,
  RotateCcw,
  ShieldCheck,
  Sparkles,
  Trophy,
  Upload,
  Zap,
  type LucideIcon,
} from "lucide-react";
import { Logo } from "./Logo";
import { LaptopScrollScene } from "./LaptopScrollScene";
import { ParticleOwlCanvas } from "./ParticleOwlCanvas";
import { ParticleShapeCanvas } from "./ParticleShapeCanvas";

/** Gold/violet particle burst from the click point (WAAPI, reduced-motion aware). */
function particleBurst(event: React.MouseEvent<HTMLElement>) {
  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  const target = event.currentTarget;
  const rect = target.getBoundingClientRect();
  const cx = event.clientX - rect.left;
  const cy = event.clientY - rect.top;
  for (let i = 0; i < 16; i++) {
    const p = document.createElement("span");
    const size = 2 + Math.random() * 3;
    const gold = i % 3 !== 0;
    p.style.cssText = `position:absolute;left:${cx}px;top:${cy}px;width:${size}px;height:${size}px;border-radius:9999px;pointer-events:none;z-index:30;background:${gold ? "#e9b45e" : "#a177ff"};box-shadow:0 0 8px ${gold ? "rgba(233,180,94,.85)" : "rgba(161,119,255,.85)"}`;
    target.appendChild(p);
    const ang = Math.random() * Math.PI * 2;
    const dist = 34 + Math.random() * 54;
    const anim = p.animate(
      [
        { transform: "translate(-50%,-50%) scale(1)", opacity: 1 },
        {
          transform: `translate(calc(-50% + ${Math.cos(ang) * dist}px), calc(-50% + ${Math.sin(ang) * dist}px)) scale(0.15)`,
          opacity: 0,
        },
      ],
      { duration: 550 + Math.random() * 350, easing: "cubic-bezier(.22,.8,.36,1)" }
    );
    anim.onfinish = () => p.remove();
  }
}

interface LandingPageProps {
  onExploreClick: () => void;
  onTryDemo: () => void;
  isLoadingDemo: boolean;
}

/** Multi-plane parallax: drifts its layer at `range` px over the section's scroll pass. */
function ParallaxY({
  children,
  range,
  className,
}: {
  children: React.ReactNode;
  range: number;
  className?: string;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const { scrollYProgress } = useScroll({ target: ref, offset: ["start end", "end start"] });
  const y = useTransform(scrollYProgress, [0, 1], [-range, range]);
  return (
    <motion.div ref={ref} style={{ y }} className={className} aria-hidden="true">
      {children}
    </motion.div>
  );
}

/** Text-scramble reveal when the kicker scrolls into view (instant if reduced motion). */
function ScrambleText({ text }: { text: string }) {
  const ref = useRef<HTMLSpanElement>(null);
  const inView = useInView(ref, { once: true, margin: "-40px" });
  const [display, setDisplay] = useState(text);
  useEffect(() => {
    if (!inView) return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      setDisplay(text);
      return;
    }
    const glyphs = "◆◇▲●■×/_<>#";
    let frame = 0;
    const id = window.setInterval(() => {
      frame += 1;
      const revealed = Math.floor(frame / 2);
      setDisplay(
        text
          .split("")
          .map((ch, i) => (i < revealed || ch === " " ? ch : glyphs[Math.floor(Math.random() * glyphs.length)]))
          .join("")
      );
      if (revealed >= text.length) {
        window.clearInterval(id);
        setDisplay(text);
      }
    }, 36);
    return () => window.clearInterval(id);
  }, [inView, text]);
  return <span ref={ref}>{display}</span>;
}

/** Count-up stat (ease-out cubic; instant under reduced motion). */
function AnimatedStat({ value, suffix = "", label }: { value: number; suffix?: string; label: string }) {
  const ref = useRef<HTMLDivElement>(null);
  const inView = useInView(ref, { once: true, margin: "-40px" });
  const [display, setDisplay] = useState(0);
  useEffect(() => {
    if (!inView) return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      setDisplay(value);
      return;
    }
    let raf = 0;
    const start = performance.now();
    const tick = (t: number) => {
      const p = Math.min(1, (t - start) / 1100);
      setDisplay(Math.round(value * (1 - Math.pow(1 - p, 3))));
      if (p < 1) raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [inView, value]);
  return (
    <div ref={ref} className="text-center">
      <div className="font-mono text-4xl font-semibold text-clavicule-gold sm:text-5xl">
        {display.toLocaleString()}
        {suffix}
      </div>
      <div className="mt-2 font-mono text-[10px] uppercase tracking-[0.18em] text-clavicule-subtle">{label}</div>
    </div>
  );
}

/** Pointer-tracked tilt + glare for landing cards (CSS vars --rx/--ry/--mx/--my). */
function tiltProps() {
  return {
    onMouseMove: (event: React.MouseEvent<HTMLElement>) => {
      const rect = event.currentTarget.getBoundingClientRect();
      const px = (event.clientX - rect.left) / rect.width;
      const py = (event.clientY - rect.top) / rect.height;
      event.currentTarget.style.setProperty("--ry", `${((px - 0.5) * 6).toFixed(2)}deg`);
      event.currentTarget.style.setProperty("--rx", `${((0.5 - py) * 6).toFixed(2)}deg`);
      event.currentTarget.style.setProperty("--mx", `${(px * 100).toFixed(1)}%`);
      event.currentTarget.style.setProperty("--my", `${(py * 100).toFixed(1)}%`);
    },
    onMouseLeave: (event: React.MouseEvent<HTMLElement>) => {
      event.currentTarget.style.setProperty("--rx", "0deg");
      event.currentTarget.style.setProperty("--ry", "0deg");
    },
  };
}

const ENGINES = [
  {
    number: "01",
    title: "Source Intelligence",
    icon: `${import.meta.env.BASE_URL}icons/icon-source-intelligence.png`,
    description:
      "Extract definitions, imports, calls and source locations without executing repository code.",
    tone: "gold",
  },
  {
    number: "02",
    title: "Project Intelligence",
    icon: `${import.meta.env.BASE_URL}icons/icon-project-intelligence.png`,
    description:
      "Read project manifests and framework signals, then inspect confidence-backed evidence and architecture findings in the workspace.",
    tone: "violet",
  },
  {
    number: "03",
    title: "Graph Intelligence",
    icon: `${import.meta.env.BASE_URL}icons/icon-graph-intelligence.png`,
    description:
      "Connect code relationships into navigable architecture, dependency, call and impact views.",
    tone: "gold",
  },
];


const STEPS = [
  {
    number: "01",
    title: "Choose a repository",
    description: "Upload a ZIP archive or import a public GitHub repository.",
    icon: `${import.meta.env.BASE_URL}icons/icon-upload.png`,
  },
  {
    number: "02",
    title: "Build a source-backed map",
    description: "Static analysis extracts code facts and relationships from the selected project.",
    icon: `${import.meta.env.BASE_URL}icons/icon-build.png`,
  },
  {
    number: "03",
    title: "Explore what connects",
    description: "Move from graph relationships to source, flow and impact views.",
    icon: `${import.meta.env.BASE_URL}icons/icon-explore.png`,
  },
];

/** Sticky stacking card: sticks at a stepped top offset and recedes
 *  (scales down) as later cards arrive over it. */
function StepCard({
  idx,
  total,
  progress,
  className,
  children,
}: {
  idx: number;
  total: number;
  progress: MotionValue<number>;
  className?: string;
  children: React.ReactNode;
}) {
  const scale = useTransform(progress, [idx / total, 1], [1, 1 - (total - 1 - idx) * 0.04]);
  return (
    <motion.div
      style={{ scale, top: `calc(6.5rem + ${idx * 16}px)` }}
      className={`sticky ${className ?? ""}`}
    >
      {children}
    </motion.div>
  );
}

/** Clean between-section transition: hairlines draw out from a rotating
 *  centre diamond, scrubbed to scroll (Zentry-style clip reveal, minimal). */
function SectionDivider() {
  const ref = useRef<HTMLDivElement>(null);
  const { scrollYProgress } = useScroll({ target: ref, offset: ["start end", "center center"] });
  const scaleX = useSpring(useTransform(scrollYProgress, [0, 1], [0, 1]), { stiffness: 120, damping: 30 });
  const diamondRotate = useTransform(scrollYProgress, [0, 1], [45, 225]);
  return (
    <div ref={ref} aria-hidden="true" className="mx-auto flex max-w-7xl items-center gap-4 px-5 py-6 sm:px-8">
      <motion.div
        style={{ scaleX }}
        className="h-px flex-1 origin-left bg-gradient-to-r from-transparent via-clavicule-gold/40 to-clavicule-gold/70"
      />
      <motion.span
        style={{ rotate: diamondRotate }}
        className="block h-2 w-2 shrink-0 bg-clavicule-gold/80 shadow-[0_0_12px_rgba(233,180,94,0.6)]"
      />
      <motion.div
        style={{ scaleX }}
        className="h-px flex-1 origin-right bg-gradient-to-l from-transparent via-clavicule-gold/40 to-clavicule-gold/70"
      />
    </div>
  );
}

/** Scroll handoff between the method slide and the closing slide: a beam draws
 *  down out of the last step, a diamond node lands, pulses, and the next slide
 *  rises into place. Scrubbed to scroll; decorative. */
function MethodHandoff() {
  const ref = useRef<HTMLDivElement>(null);
  const { scrollYProgress } = useScroll({ target: ref, offset: ["start 0.95", "end 0.35"] });
  const progress = useSpring(scrollYProgress, { stiffness: 150, damping: 26, mass: 0.35 });
  const beamScale = useTransform(progress, [0.05, 0.7], [0, 1]);
  const lineScale = useTransform(progress, [0.2, 0.85], [0.04, 1]);
  const nodeScale = useTransform(progress, [0.4, 0.8], [0.35, 1]);
  const nodeRotate = useTransform(progress, [0, 1], [0, 225]);
  const ringScale = useTransform(progress, [0.5, 1], [0.3, 2.8]);
  const ringOpacity = useTransform(progress, [0.5, 0.78, 1], [0, 0.55, 0]);
  const haloOpacity = useTransform(progress, [0.35, 0.9], [0, 1]);
  const labelOpacity = useTransform(progress, [0.65, 0.95], [0, 1]);
  const labelY = useTransform(progress, [0.65, 0.95], [14, 0]);
  return (
    <div
      ref={ref}
      aria-hidden="true"
      className="v2-handoff relative flex h-[38vh] min-h-[300px] items-center justify-center overflow-hidden border-y border-clavicule-line/50"
    >
      <ParticleShapeCanvas shape="wave" className="absolute inset-0 h-full w-full opacity-40" />

      {/* Flanking hairlines draw outward from the node. */}
      <motion.span
        style={{ scaleX: lineScale }}
        className="absolute left-0 right-1/2 top-1/2 h-px origin-right bg-gradient-to-l from-clavicule-gold/70 via-clavicule-gold/25 to-transparent"
      />
      <motion.span
        style={{ scaleX: lineScale }}
        className="absolute left-1/2 right-0 top-1/2 h-px origin-left bg-gradient-to-r from-clavicule-gold/70 via-clavicule-gold/25 to-transparent"
      />

      {/* Beam continues the method section's step line down into the node. */}
      <motion.span
        style={{ scaleY: beamScale }}
        className="absolute left-1/2 top-0 h-1/2 w-px origin-top bg-gradient-to-b from-clavicule-gold/10 via-clavicule-gold/50 to-clavicule-gold"
      >
        <span className="v2-handoff-spark" />
      </motion.span>

      {/* Halo */}
      <motion.span
        style={{ opacity: haloOpacity }}
        className="pointer-events-none absolute h-56 w-56 rounded-full bg-[radial-gradient(circle,rgba(233,180,94,0.16),transparent_65%)] blur-2xl"
      />
      {/* Pulse ring */}
      <motion.span
        style={{ scale: ringScale, opacity: ringOpacity }}
        className="pointer-events-none absolute h-24 w-24 rounded-full border border-clavicule-gold/60"
      />

      {/* Diamond node: the map, handed over. */}
      <motion.div style={{ scale: nodeScale, rotate: nodeRotate }} className="relative z-10 grid h-20 w-20 place-items-center">
        <span className="absolute inset-0 rotate-45 border border-clavicule-gold/60" />
        <span className="absolute inset-[0.6rem] rotate-45 border border-clavicule-violet/45" />
        <span className="absolute inset-[1.15rem] rotate-45 border border-clavicule-gold/30" />
        <span className="h-1.5 w-1.5 rotate-45 bg-clavicule-gold shadow-[0_0_18px_rgba(233,180,94,0.9)]" />
      </motion.div>

      <motion.p
        style={{ opacity: labelOpacity, y: labelY }}
        className="absolute bottom-9 px-6 text-center font-mono text-[10px] uppercase tracking-[0.34em] text-clavicule-muted"
      >
        The map comes with you
      </motion.p>
    </div>
  );
}

/** The closing slide opens out of the handoff core: a circular reveal centred
 *  on the diamond node above the section, so "One upload. The whole map." grows
 *  from that point instead of sliding up. Scroll-driven in JS because CSS
 *  `view()` timelines do not advance inside the landing's clipped root. */
function CoreReveal({ children, className }: { children: React.ReactNode; className?: string }) {
  const ref = useRef<HTMLElement>(null);
  const reduce = useReducedMotion();
  const { scrollYProgress } = useScroll({ target: ref, offset: ["start end", "start 0.3"] });
  const p = useSpring(scrollYProgress, { stiffness: 130, damping: 30, mass: 0.4 });
  const clipPath = useTransform(p, (value) => `circle(${(value * 135).toFixed(2)}vmax at 50% calc(-19vh))`);
  return (
    <motion.section ref={ref} style={reduce ? undefined : { clipPath }} className={className}>
      {children}
    </motion.section>
  );
}

export const LandingPage: React.FC<LandingPageProps> = ({
  onExploreClick,
  onTryDemo,
  isLoadingDemo,
}) => {
  // Easter eggs: click the hero owl 5x, or type "owl" anywhere on the page.
  const [owlClicks, setOwlClicks] = useState(0);
  const [owlFlip, setOwlFlip] = useState(0);
  const eggTimer = useRef<number | undefined>(undefined);
  useEffect(() => {
    let typed = "";
    const onKey = (event: KeyboardEvent) => {
      typed = (typed + event.key.toLowerCase()).slice(-3);
      if (typed === "owl") setOwlFlip((n) => n + 1);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);
  // Memory game: 12 cards, 6 royal pairs. Play reveals all, flips them away
  // (staggered), then matching pairs stay lit in gold.
  type MemCard = {
    id: string;
    rank: string;
    suit: string;
    img: string;
    Icon: LucideIcon;
    tone: "gold" | "violet";
    faceUp: boolean;
    matched: boolean;
  };
  const MEM_PAIRS = [
    { rank: "K", suit: "\u25c6", Icon: Crown, tone: "gold", img: `${import.meta.env.BASE_URL}cards/card-K.png` },
    { rank: "Q", suit: "\u25b2", Icon: Gem, tone: "violet", img: `${import.meta.env.BASE_URL}cards/card-Q.png` },
    { rank: "J", suit: "\u25cf", Icon: Sparkles, tone: "gold", img: `${import.meta.env.BASE_URL}cards/card-J.png` },
    { rank: "A", suit: "\u25a0", Icon: Zap, tone: "violet", img: `${import.meta.env.BASE_URL}cards/card-A.png` },
    { rank: "10", suit: "\u2726", Icon: Eye, tone: "gold", img: `${import.meta.env.BASE_URL}cards/card-10.png` },
    { rank: "\u25c6", suit: "\u2b23", Icon: Layers, tone: "violet", img: `${import.meta.env.BASE_URL}cards/card-X.png` },
  ] as const;
  const [gameMode, setGameMode] = useState<"idle" | "preview" | "playing" | "won">("idle");
  const [memCards, setMemCards] = useState<MemCard[]>([]);
  const [memFirst, setMemFirst] = useState<number | null>(null);
  const [memLock, setMemLock] = useState(false);
  const [memStagger, setMemStagger] = useState(false);
  const [memMoves, setMemMoves] = useState(0);
  const [memPhase, setMemPhase] = useState("");
  const [memSwapping, setMemSwapping] = useState<string[]>([]);
  const memTimerRef = useRef<number | undefined>(undefined);
  const memTimers = useRef<number[]>([]);
  const memOrderRef = useRef<string[]>([]);
  const clearMemTimers = () => {
    window.clearTimeout(memTimerRef.current);
    memTimers.current.forEach((id) => window.clearTimeout(id));
    memTimers.current = [];
  };
  /** Two cards trade slots per step; framer `layout` glides both across the grid. */
  const shuffleMemCards = (steps: number, gap: number) => {
    for (let step = 0; step < steps; step++) {
      memTimers.current.push(
        window.setTimeout(() => {
          const order = [...memOrderRef.current];
          if (order.length < 2) return;
          const a = Math.floor(Math.random() * order.length);
          let b = Math.floor(Math.random() * order.length);
          if (a === b) b = (b + 1) % order.length;
          const pair = [order[a], order[b]];
          [order[a], order[b]] = [order[b], order[a]];
          memOrderRef.current = order;
          setMemSwapping(pair);
          setMemCards((cards) => {
            const byId = new Map(cards.map((card) => [card.id, card]));
            return order
              .map((id) => byId.get(id))
              .filter((card): card is MemCard => Boolean(card));
          });
        }, step * gap)
      );
      memTimers.current.push(
        window.setTimeout(() => setMemSwapping([]), step * gap + Math.round(gap * 0.8))
      );
    }
  };
  const startMemoryGame = () => {
    const deck: MemCard[] = MEM_PAIRS.flatMap((pair) =>
      [0, 1].map((copy) => ({
        id: `${pair.rank}-${copy}`,
        rank: pair.rank,
        suit: pair.suit,
        img: pair.img,
        Icon: pair.Icon,
        tone: pair.tone,
        faceUp: true,
        matched: false,
      }))
    );
    for (let i = deck.length - 1; i > 0; i--) {
      const j = Math.floor(Math.random() * (i + 1));
      [deck[i], deck[j]] = [deck[j], deck[i]];
    }
    clearMemTimers();
    memOrderRef.current = deck.map((card) => card.id);
    setMemCards(deck);
    setMemSwapping([]);
    setMemMoves(0);
    setMemFirst(null);
    setMemLock(true);
    setMemStagger(true);
    setGameMode("preview");
    setMemPhase("Memorise the deck");
    memTimerRef.current = window.setTimeout(() => {
      // Flip everything away, then run the shuffle while the table is face-down.
      setMemCards((cards) => cards.map((card) => ({ ...card, faceUp: false })));
      setMemPhase("Shuffling");
      memTimerRef.current = window.setTimeout(() => {
        setGameMode("playing");
        setMemStagger(false);
        shuffleMemCards(9, 270);
        memTimers.current.push(
          window.setTimeout(() => {
            setMemPhase("");
            setMemLock(false);
          }, 9 * 270 + 320)
        );
      }, 1250);
    }, 1500);
    window.setTimeout(() => {
      document.getElementById("memory-table")?.scrollIntoView({ behavior: "smooth", block: "center" });
    }, 90);
  };
  const exitMemoryGame = () => {
    clearMemTimers();
    setGameMode("idle");
    setMemCards([]);
    setMemFirst(null);
    setMemLock(false);
    setMemStagger(false);
    setMemPhase("");
    setMemSwapping([]);
    memOrderRef.current = [];
  };
  // Escape leaves the table; the page stays scrollable the whole time.
  useEffect(() => {
    if (gameMode === "idle") return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") exitMemoryGame();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [gameMode]);
  useEffect(() => {
    if (gameMode !== "won") return;
    const id = window.setTimeout(() => exitMemoryGame(), 3000);
    return () => window.clearTimeout(id);
  }, [gameMode]);

  const flipMemCard = (idx: number) => {
    if (memLock || gameMode !== "playing") return;
    const card = memCards[idx];
    if (!card || card.faceUp) return;
    const next = memCards.map((c, i) => (i === idx ? { ...c, faceUp: true } : c));
    setMemCards(next);
    if (memFirst === null) {
      setMemFirst(idx);
      return;
    }
    setMemMoves((m) => m + 1);
    if (memCards[memFirst].rank === card.rank) {
      const matchedCards = next.map((c, i) => (i === idx || i === memFirst ? { ...c, matched: true } : c));
      setMemCards(matchedCards);
      setMemFirst(null);
      if (matchedCards.every((c) => c.matched)) setGameMode("won");
    } else {
      const firstIdx = memFirst;
      setMemFirst(null);
      setMemLock(true);
      window.setTimeout(() => {
        setMemCards((cs) => cs.map((c, i) => (i === idx || i === firstIdx ? { ...c, faceUp: false } : c)));
        setMemLock(false);
      }, 850);
    }
  };

  const pokeOwl = () => {
    setOwlClicks((n) => {
      const next = n + 1;
      if (next >= 5) {
        window.clearTimeout(eggTimer.current);
        eggTimer.current = window.setTimeout(() => setOwlClicks(0), 4000);
        return 5;
      }
      return next;
    });
  };
  const { scrollYProgress } = useScroll();
  const scrollVelocity = useVelocity(scrollYProgress);
  const smoothVelocity = useSpring(scrollVelocity, { damping: 50, stiffness: 400 });
  const marqueeSkew = useTransform(smoothVelocity, [-0.4, 0.4], [-3.5, 3.5]);
  const owlDrift = useTransform(scrollYProgress, [0, 0.12], [0, 110]);
  const methodRef = useRef<HTMLDivElement>(null);
  const methodProgress = useScroll({ target: methodRef, offset: ["start 0.8", "end 0.35"] });
  const capabilities = [
    { title: "Architecture & dependencies", tag: "Module → file → class", icon: `${import.meta.env.BASE_URL}icons/icon-architecture.png` },
    { title: "Call graph & execution flow", tag: "Entry → call chains", icon: `${import.meta.env.BASE_URL}icons/icon-execution-flow.png` },
    { title: "Read-only source explorer", tag: "file:line · jump to source", icon: `${import.meta.env.BASE_URL}icons/icon-source-explorer.png` },
    { title: "Change impact", tag: "Blast radius first", icon: `${import.meta.env.BASE_URL}icons/icon-change-impact.png` },
    { title: "Graph-local symbol filtering", tag: "Search the loaded graph", icon: `${import.meta.env.BASE_URL}icons/icon-symbol-filtering.png` },
    { title: "Local SLM analyst", tag: "0-token routes · citations", icon: `${import.meta.env.BASE_URL}icons/icon-slm-analyst.png` },
  ];
  const marqueeItems = [
    "Architecture graph",
    "Call graph",
    "Execution flow",
    "Change impact",
    "Source explorer",
    "SynthLM analyst",
    "COBOL included",
    "Read-only by design",
  ];

  return (
  <div id="top" className="cv-app cv-landing relative isolate min-h-screen overflow-hidden">
    <motion.div
      aria-hidden="true"
      className="fixed inset-x-0 top-0 z-50 h-[2px] origin-left bg-gradient-to-r from-clavicule-gold via-clavicule-violet to-clavicule-gold"
      style={{ scaleX: scrollYProgress }}
    />
    <motion.div aria-hidden="true" style={{ y: owlDrift }} className="pointer-events-none fixed inset-0 -z-10 overflow-hidden">
      <ParticleOwlCanvas className="absolute right-[-8rem] top-[7rem] h-[28rem] w-[28rem] max-w-none opacity-50 [mask-image:radial-gradient(circle_at_center,black_62%,transparent_88%)] sm:right-[1rem] sm:top-[7.5rem] sm:h-[40rem] sm:w-[58rem] sm:opacity-80" />
      <div className="cv-ambient-grid absolute inset-x-0 top-0 h-[40rem] opacity-60" />
      <div className="absolute -top-64 left-[15%] h-[34rem] w-[34rem] rounded-full bg-clavicule-violetDeep/10 blur-[130px]" />
      <div className="absolute right-[-14rem] top-[25rem] h-[30rem] w-[30rem] rounded-full bg-clavicule-gold/5 blur-[130px]" />
    </motion.div>

    <header className="relative z-20 border-b border-clavicule-line/70 bg-clavicule-void/85">
      <div className="mx-auto flex min-h-[4.5rem] max-w-7xl items-center justify-between gap-4 px-5 sm:px-8">
        <a href="#top" aria-label="Clavicule home" className="rounded-md">
          <Logo size="md" />
        </a>
        <nav aria-label="Main navigation" className="hidden items-center gap-8 md:flex">
          <a className="text-xs text-clavicule-muted transition-colors hover:text-clavicule-ivory" href="#engines">
            Intelligence
          </a>
          <a className="text-xs text-clavicule-muted transition-colors hover:text-clavicule-ivory" href="#capabilities">
            Capabilities
          </a>
          <a className="text-xs text-clavicule-muted transition-colors hover:text-clavicule-ivory" href="#method">
            How it works
          </a>
        </nav>
        <div className="flex items-center gap-2 sm:gap-3">
          <button
            type="button"
            onClick={onTryDemo}
            disabled={isLoadingDemo}
            onMouseMove={(event) => { const r = event.currentTarget.getBoundingClientRect(); event.currentTarget.style.transform = `translate(${(((event.clientX - r.left) / r.width - 0.5) * 8).toFixed(1)}px, ${(((event.clientY - r.top) / r.height - 0.5) * 6).toFixed(1)}px)`; }} onMouseLeave={(event) => { event.currentTarget.style.transform = ""; }}
            className="cv-button cv-button-secondary min-h-10 px-3 text-[11px] sm:px-4 sm:text-xs transition-transform duration-150"
          >
            <Play className="h-3.5 w-3.5 text-clavicule-gold" />
            <span className="hidden sm:inline">{isLoadingDemo ? "Opening presentation..." : "Presentation mode"}</span>
            <span className="sm:hidden">{isLoadingDemo ? "Loading" : "Presentation"}</span>
          </button>
          <button
            type="button"
            onClick={(event) => {
              particleBurst(event);
              onExploreClick();
            }}
            className="cv-button cv-button-primary min-h-10 px-3 text-[11px] sm:px-4 sm:text-xs"
          >
            <span>Explore your codebase</span>
            <ArrowRight className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>
    </header>

    <LaptopScrollScene />

    <main>
      <section
        className="v2-hero-spot relative mx-auto grid max-w-7xl items-center gap-14 px-5 pb-20 pt-16 sm:px-8 sm:pt-24 lg:grid-cols-[0.94fr_1.06fr] lg:gap-12 lg:pb-28 lg:pt-24"
        onMouseMove={(event) => {
          const rect = event.currentTarget.getBoundingClientRect();
          event.currentTarget.style.setProperty("--mx", `${(((event.clientX - rect.left) / rect.width) * 100).toFixed(1)}%`);
          event.currentTarget.style.setProperty("--my", `${(((event.clientY - rect.top) / rect.height) * 100).toFixed(1)}%`);
        }}
      >
        <motion.div
          initial={{ opacity: 0, y: 14 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.55, ease: "easeOut" }}
          className="relative z-10 max-w-2xl"
        >
          <img
            key={owlFlip}
            src={`${import.meta.env.BASE_URL}logo-owl.png`}
            alt=""
            aria-hidden="true"
            draggable={false}
            title="The owl sees all. Click it (five times)."
            onClick={pokeOwl}
            className={`v2-owl-hover mb-6 h-28 w-auto cursor-pointer drop-shadow-[0_12px_32px_rgba(128,82,165,0.35)] ${
              owlFlip > 0 ? "v2-owl-flip" : ""
            }`}
          />
          {owlClicks >= 5 && (
            <p role="status" className="cv-badge mb-6 font-mono text-[10px] uppercase tracking-[0.14em] text-clavicule-gold">
              The owl approves of this codebase.
            </p>
          )}
          <div className="cv-badge mb-7">
            <ShieldCheck className="h-3.5 w-3.5" />
            <span>READ-ONLY CODE INTELLIGENCE</span>
          </div>
          <div className="cv-kicker mb-3">
            <ScrambleText text="CLAVICULE" />
          </div>
          <h1 className="cv-display max-w-[12ch] text-[clamp(3.35rem,7vw,6.15rem)] leading-[0.98]">
            See the <span className="v2-shimmer-text">whole codebase.</span>
          </h1>
          <p className="mt-6 max-w-xl text-sm leading-7 text-clavicule-muted sm:text-base sm:leading-8">
            Turn an unfamiliar repository into an interactive map of source, architecture,
            dependencies, execution flow and change impact.
          </p>
          <p className="mt-4 max-w-lg border-l border-clavicule-gold/40 pl-4 text-xs leading-6 text-clavicule-subtle sm:text-sm">
            Static analysis only — nothing is executed. Every claim carries
            file:line evidence you can open and check.
          </p>
          <div className="mt-8 flex flex-wrap items-center gap-3">
            <button
              type="button"
              onClick={(event) => {
                particleBurst(event);
                onExploreClick();
              }}
              className="cv-button cv-button-primary v2-live-border transition-transform duration-150"
              onMouseMove={(event) => {
                const rect = event.currentTarget.getBoundingClientRect();
                const dx = (event.clientX - rect.left - rect.width / 2) * 0.16;
                const dy = (event.clientY - rect.top - rect.height / 2) * 0.3;
                event.currentTarget.style.transform = `translate(${dx.toFixed(1)}px, ${dy.toFixed(1)}px)`;
              }}
              onMouseLeave={(event) => {
                event.currentTarget.style.transform = "";
              }}
            >
              <Upload className="h-4 w-4" />
              Explore your codebase
              <ArrowRight className="h-4 w-4" />
            </button>
            <button
              type="button"
              onClick={onTryDemo}
              disabled={isLoadingDemo}
              onMouseMove={(event) => { const r = event.currentTarget.getBoundingClientRect(); event.currentTarget.style.transform = `translate(${(((event.clientX - r.left) / r.width - 0.5) * 8).toFixed(1)}px, ${(((event.clientY - r.top) / r.height - 0.5) * 6).toFixed(1)}px)`; }} onMouseLeave={(event) => { event.currentTarget.style.transform = ""; }}
              className="cv-button cv-button-secondary transition-transform duration-150"
            >
              <Play className="h-4 w-4 text-clavicule-gold" />
              {isLoadingDemo ? "Opening presentation..." : "Presentation mode"}
            </button>
          </div>
          <a
            href="#method"
            className="mt-9 inline-flex items-center gap-2 text-[11px] font-mono uppercase tracking-[0.14em] text-clavicule-subtle transition-colors hover:text-clavicule-gold"
          >
            Discover the method
            <ArrowDown className="h-3.5 w-3.5" />
          </a>
          <dl className="mt-10 flex flex-wrap gap-x-8 gap-y-3" aria-label="Platform facts">
            <div className="flex flex-col gap-1">
              <dt className="font-mono text-[10px] uppercase tracking-[0.16em] text-clavicule-subtle">Analyst</dt>
              <dd className="font-mono text-xs text-clavicule-ivory">SynthLM · local SLM</dd>
            </div>
            <div className="flex flex-col gap-1">
              <dt className="font-mono text-[10px] uppercase tracking-[0.16em] text-clavicule-subtle">Evidence</dt>
              <dd className="font-mono text-xs text-clavicule-ivory">file:line citations</dd>
            </div>
            <div className="flex flex-col gap-1">
              <dt className="font-mono text-[10px] uppercase tracking-[0.16em] text-clavicule-subtle">Access</dt>
              <dd className="font-mono text-xs text-clavicule-ivory">Read-only · no execution</dd>
            </div>
          </dl>
        </motion.div>

        <div aria-hidden="true" className="relative hidden lg:block" />
      </section>

      <motion.div style={{ skewX: marqueeSkew }} className="v2-marquee overflow-hidden border-y border-clavicule-line/50 py-3.5" aria-hidden="true">
        <div className="v2-marquee-track">
          {[0, 1].map((copy) => (
            <div key={copy} className="flex shrink-0 items-center gap-8 pr-8">
              {marqueeItems.map((item) => (
                <span key={item} className="flex items-center gap-8 font-mono text-[10px] uppercase tracking-[0.24em] text-clavicule-subtle">
                  <span>{item}</span>
                  <span className="text-clavicule-gold">◆</span>
                </span>
              ))}
            </div>
          ))}
        </div>
      </motion.div>

      <section id="engines" className="relative scroll-mt-20 overflow-hidden border-y border-clavicule-line/60 bg-clavicule-obsidian/70">
        <ParallaxY range={-26} className="pointer-events-none absolute inset-0">
          <ParticleShapeCanvas shape="cluster" className="h-full w-full opacity-70" />
        </ParallaxY>
        <div className="v2-scrub-reveal relative mx-auto max-w-7xl px-5 py-16 sm:px-8 lg:py-20">
          <div className="mb-9 max-w-2xl">
            <div className="cv-kicker">
              <ScrambleText text="Three intelligence layers" />
            </div>
            <motion.h2 className="cv-display mt-3 text-4xl leading-tight sm:text-5xl" initial={{ clipPath: "inset(0 100% 0 0)" }} whileInView={{ clipPath: "inset(0 0% 0 0)" }} viewport={{ once: true, margin: "-60px" }} transition={{ duration: 0.8, ease: [0.22, 0.8, 0.36, 1] }}>
              One repository. Three ways to understand it.
            </motion.h2>
            <p className="mt-4 text-sm leading-7 text-clavicule-muted">
              Clavicule turns source evidence into project context and a graph you can inspect.
            </p>
          </div>
          <div className="grid gap-3 md:grid-cols-3">
            {ENGINES.map((engine, i) => (
              <motion.article
                key={engine.number}
                className="cv-panel v2-scanline v2-live-border group overflow-hidden p-5 transition-colors hover:border-clavicule-gold/30 sm:p-6"
                initial={{ opacity: 0, y: 22, clipPath: "inset(0 0 100% 0)" }}
                whileInView={{ opacity: 1, y: 0, clipPath: "inset(0 0 0% 0)" }}
                viewport={{ once: true, margin: "-60px" }}
                transition={{ duration: 0.55, delay: i * 0.09, ease: "easeOut" }}
                {...tiltProps()}
              >
                <span
                  aria-hidden="true"
                  className="pointer-events-none absolute -right-2 -top-6 select-none font-mono text-[7.5rem] font-semibold leading-none text-white/[0.045]"
                >
                  {engine.number}
                </span>
                <div className="v2-float-card" style={{ animationDelay: `${i * 0.7}s` }}>
                <div className="relative flex items-center justify-between">
                  <span className="font-mono text-[10px] tracking-[0.14em] text-clavicule-subtle">{engine.number}</span>
                  <img
                    src={engine.icon}
                    alt=""
                    aria-hidden="true"
                    draggable={false}
                    className="v2-float h-16 w-16 object-contain"
                    style={{ animationDelay: `${i * 0.5}s` }}
                  />
                </div>
                <h3 className="mt-7 text-sm font-semibold tracking-wide text-clavicule-ivory">{engine.title}</h3>
                <p className="mt-2 text-xs leading-6 text-clavicule-muted">{engine.description}</p>
                </div>
              </motion.article>
            ))}
          </div>
        </div>
      </section>

      <SectionDivider />

      <section id="capabilities" className="v2-scrub-reveal scroll-mt-20 mx-auto max-w-7xl px-5 py-16 sm:px-8 lg:py-20">
        <div className="mb-9 flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
          <div>
            <div className="cv-kicker">
              <ScrambleText text="Explore with evidence" />
            </div>
            <motion.h2 className="cv-display mt-3 text-4xl leading-tight sm:text-5xl" initial={{ clipPath: "inset(0 100% 0 0)" }} whileInView={{ clipPath: "inset(0 0% 0 0)" }} viewport={{ once: true, margin: "-60px" }} transition={{ duration: 0.8, ease: [0.22, 0.8, 0.36, 1] }}>A map made to be followed.</motion.h2>
          </div>
          <p className="max-w-md text-sm leading-6 text-clavicule-muted">
            Every view reads the same canonical analysis of your selected repository.
            In local mode nothing leaves your machine; model answers run on your own Ollama.
          </p>
        </div>
        {gameMode === "idle" ? (
          <>
            <div className="mb-6 flex flex-wrap items-center gap-3">
              <button
                type="button"
                onClick={(event) => {
                  particleBurst(event);
                  startMemoryGame();
                }}
                onMouseMove={(event) => { const r = event.currentTarget.getBoundingClientRect(); event.currentTarget.style.transform = `translate(${(((event.clientX - r.left) / r.width - 0.5) * 10).toFixed(1)}px, ${(((event.clientY - r.top) / r.height - 0.5) * 8).toFixed(1)}px)`; }}
                onMouseLeave={(event) => { event.currentTarget.style.transform = ""; }}
                className="cv-button cv-button-primary v2-live-border transition-transform duration-150"
              >
                <Play className="h-4 w-4" />
                Play the memory game
              </button>
              <span className="font-mono text-[10px] uppercase tracking-[0.16em] text-clavicule-subtle">
                Flip away · watch the cards shuffle · find the six royal pairs
              </span>
            </div>
            <div className="grid auto-rows-[10.5rem] gap-3 sm:grid-cols-2 lg:grid-cols-3 lg:grid-flow-dense">
              {capabilities.map((item, index) => (
                <motion.article
                  key={item.title}
                  className="cv-card v2-tilt v2-live-border p-5"
                  initial={{ opacity: 0, y: 22, clipPath: "inset(0 0 100% 0)" }}
                  whileInView={{ opacity: 1, y: 0, clipPath: "inset(0 0 0% 0)" }}
                  viewport={{ once: true, margin: "-40px" }}
                  transition={{ duration: 0.5, delay: (index % 3) * 0.07, ease: "easeOut" }}
                  {...tiltProps()}
                >
                  <div className="v2-float-card flex h-full flex-col" style={{ animationDelay: `${index * 0.6}s` }}>
                    <div className="flex items-start justify-between">
                      <img src={item.icon} alt="" aria-hidden="true" draggable={false} className="v2-float h-14 w-14 object-contain" style={{ animationDelay: `${index * 0.4}s` }} />
                      <span className="font-mono text-[9px] tracking-[0.14em] text-clavicule-subtle">
                        0{index + 1}
                      </span>
                    </div>
                    <h3 className="mt-auto pt-5 text-sm font-semibold text-clavicule-ivory">{item.title}</h3>
                    <p className="mt-2 font-mono text-[10px] uppercase tracking-[0.16em] text-clavicule-gold/80">{item.tag}</p>
                  </div>
                </motion.article>
              ))}
            </div>
          </>
        ) : (
          <div id="memory-table" className="cv-view-enter">
            {/* Inline controls: the page keeps scrolling, nothing is locked. */}
            <div className="mb-5 flex flex-wrap items-center gap-x-4 gap-y-2">
              <span className="font-mono text-[11px] uppercase tracking-[0.14em] text-clavicule-muted">
                Moves <span className="text-clavicule-gold">{memMoves}</span>
              </span>
              <span className="font-mono text-[11px] uppercase tracking-[0.14em] text-clavicule-muted">
                Pairs <span className="text-clavicule-gold">{memCards.filter((c) => c.matched).length / 2} / 6</span>
              </span>
              {memPhase && (
                <span role="status" aria-live="polite" className="flex items-center gap-2 font-mono text-[11px] uppercase tracking-[0.14em] text-clavicule-gold">
                  <span className="v2-mem-phase-dot" aria-hidden="true" />
                  {memPhase}
                </span>
              )}
              <div className="ml-auto flex items-center gap-2">
                <button
                  type="button"
                  onClick={(event) => {
                    particleBurst(event);
                    startMemoryGame();
                  }}
                  className="cv-button cv-button-secondary v2-live-border min-h-9 px-3 text-[11px]"
                >
                  <RotateCcw className="h-3.5 w-3.5" /> Restart
                </button>
                <button
                  type="button"
                  onClick={exitMemoryGame}
                  className="cv-button cv-button-primary v2-live-border min-h-9 px-3 text-[11px]"
                >
                  <ArrowRight className="h-3.5 w-3.5 rotate-180" /> Back to capabilities
                </button>
              </div>
            </div>
            <div
              className={`relative grid w-full max-w-[min(1240px,94vw,150vh)] grid-cols-4 gap-3 lg:grid-cols-6 ${
                memPhase === "Shuffling" ? "is-shuffling" : ""
              }`}
            >
              {memCards.map((card, idx) => (
                <motion.button
                  key={card.id}
                  layout
                  transition={{ type: "spring", stiffness: 700, damping: 52, mass: 0.55 }}
                  initial={{ opacity: 0, scale: 0.82, rotate: -8 }}
                  animate={{
                    opacity: 1,
                    scale: memSwapping.includes(card.id) ? 1.05 : 1,
                    rotate: memSwapping.includes(card.id) ? (idx % 2 === 0 ? -2.5 : 2.5) : 0,
                  }}
                  whileTap={{ scale: 0.97 }}
                  style={{ zIndex: memSwapping.includes(card.id) ? 6 : 1 }}
                  type="button"
                  onClick={() => flipMemCard(idx)}
                  aria-label={card.faceUp || card.matched ? `${card.rank} card` : "Face-down card"}
                  className={`v2-mem-card ${memSwapping.includes(card.id) ? "is-swapping" : ""}`}
                >
                  <div
                    className={`v2-mem-inner ${card.faceUp ? "is-face-up" : ""}`}
                    style={{ transitionDelay: memStagger ? `${idx * 70}ms` : "0ms" }}
                  >
                    <span className="v2-mem-face v2-mem-back">
                      <img src={`${import.meta.env.BASE_URL}logo-owl.png`} alt="" aria-hidden="true" draggable={false} className="v2-owl-gold h-24 w-auto opacity-95" />
                      <span className="font-mono text-[8px] uppercase tracking-[0.28em] text-clavicule-subtle">Clavicule</span>
                    </span>
                    <span className={`v2-mem-face v2-mem-front ${card.matched ? "is-matched" : ""}`}>
                      <img src={card.img} alt="" aria-hidden="true" draggable={false} className="absolute inset-0 h-full w-full object-cover" />
                    </span>
                  </div>
                </motion.button>
              ))}
            </div>
            {gameMode === "won" && (
              <motion.p
                role="status"
                initial={{ opacity: 0, y: 14 }}
                animate={{ opacity: 1, y: 0 }}
                className="v2-mem-win mt-6 flex items-center justify-center gap-2 text-center font-mono text-xs uppercase tracking-[0.18em] text-clavicule-gold"
              >
                <Trophy className="h-4 w-4" /> All six pairs in {memMoves} moves — the owl always wins. Restoring your map…
              </motion.p>
            )}
          </div>
        )}
      </section>

      <SectionDivider />

      <section id="method" className="relative scroll-mt-20 overflow-hidden border-y border-clavicule-line/60 bg-clavicule-obsidian/65">
        <ParallaxY range={18} className="pointer-events-none absolute inset-x-0 bottom-0 h-44 opacity-60">
          <ParticleShapeCanvas shape="wave" className="h-full w-full" />
        </ParallaxY>
        <div className="v2-scrub-reveal relative mx-auto grid max-w-7xl gap-10 px-5 py-16 sm:px-8 lg:grid-cols-[0.8fr_1.2fr] lg:items-start lg:py-20">
          <div className="lg:sticky lg:top-28">
            <div className="cv-kicker">
              <ScrambleText text="From upload to understanding" />
            </div>
            <motion.h2 className="cv-display mt-3 text-4xl leading-tight sm:text-5xl" initial={{ clipPath: "inset(0 100% 0 0)" }} whileInView={{ clipPath: "inset(0 0% 0 0)" }} viewport={{ once: true, margin: "-60px" }} transition={{ duration: 0.8, ease: [0.22, 0.8, 0.36, 1] }}>A careful path through unfamiliar code.</motion.h2>
            <p className="mt-4 text-sm leading-7 text-clavicule-muted">
              Static analysis builds a navigable map while keeping the original source untouched.
            </p>
          </div>
          <div ref={methodRef} className="relative space-y-6 pb-12">
            {STEPS.map((step, idx) => (
              <StepCard
                key={step.number}
                idx={idx}
                total={STEPS.length}
                progress={methodProgress.scrollYProgress}
                className="cv-panel v2-live-border flex gap-4 p-4 sm:gap-5 sm:p-5"
              >
                <img
                  src={step.icon}
                  alt=""
                  aria-hidden="true"
                  draggable={false}
                  className="h-12 w-12 shrink-0 object-contain"
                />
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                    <span className="font-mono text-[9px] tracking-[0.15em] text-clavicule-gold">STEP {step.number}</span>
                    <h3 className="text-sm font-semibold text-clavicule-ivory">{step.title}</h3>
                  </div>
                  <p className="mt-1.5 text-xs leading-5 text-clavicule-muted">{step.description}</p>
                </div>
                <ArrowRight className="mt-3 hidden h-4 w-4 shrink-0 text-clavicule-subtle sm:block" />
              </StepCard>
            ))}
          </div>
        </div>
      </section>
    </main>

    <MethodHandoff />

    <CoreReveal className="mx-auto max-w-7xl px-5 py-20 sm:px-8 lg:py-24">
      <div className="grid items-end gap-8 lg:grid-cols-[1.4fr_0.6fr]">
        <h2 className="cv-display text-[clamp(2.6rem,5.5vw,4.8rem)] leading-[1.04]">
          <span className="block overflow-hidden pb-[0.12em] -mb-[0.12em]">
            <motion.span
              className="block"
              initial={{ y: "110%" }}
              whileInView={{ y: 0 }}
              viewport={{ once: true, margin: "-80px" }}
              transition={{ duration: 0.75, ease: [0.22, 0.8, 0.36, 1] }}
            >
              One upload.
            </motion.span>
          </span>
          <span className="block overflow-hidden pb-[0.12em] -mb-[0.12em]">
            <motion.span
              className="v2-shimmer-text block"
              initial={{ y: "110%" }}
              whileInView={{ y: 0 }}
              viewport={{ once: true, margin: "-80px" }}
              transition={{ duration: 0.75, delay: 0.14, ease: [0.22, 0.8, 0.36, 1] }}
            >
              The whole map.
            </motion.span>
          </span>
        </h2>
        <p className="max-w-sm text-sm leading-7 text-clavicule-muted">
          Drop a ZIP or paste a public GitHub URL. The analyzer extracts, parses, and
          graphs the source — then every view ahead reads from that single map.
        </p>
      </div>
    </CoreReveal>

    <section aria-label="Platform facts" className="relative overflow-hidden border-y border-clavicule-line/60 bg-clavicule-obsidian/60">
      <ParallaxY range={34} className="pointer-events-none absolute inset-0 flex items-center justify-center opacity-70">
        <ParticleShapeCanvas shape="ring" className="h-[26rem] w-[42rem] max-w-none" />
      </ParallaxY>
      <div className="relative mx-auto grid max-w-7xl grid-cols-2 gap-8 px-5 py-12 sm:px-8 lg:grid-cols-4">
        <AnimatedStat value={17} suffix="+" label="Repos benchmarked end-to-end" />
        <AnimatedStat value={473} label="Backend tests passing" />
        <AnimatedStat value={3} label="Intelligence engines, one workspace" />
        <AnimatedStat value={0} label="Model tokens on deterministic routes" />
      </div>
    </section>

    <footer className="mx-auto flex max-w-7xl flex-col gap-5 px-5 py-8 sm:flex-row sm:items-center sm:justify-between sm:px-8">
      <div className="flex items-center gap-4">
        <Logo size="sm" />
        <span className="h-7 w-px bg-clavicule-line" aria-hidden="true" />
        <span className="text-[11px] text-clavicule-subtle">Built by Team Eternals</span>
      </div>
      <p className="max-w-lg text-[11px] leading-5 text-clavicule-subtle sm:text-right">
        Read-only by design. Repository source is analyzed, never executed by the frontend.
      </p>
    </footer>
  </div>
  );
};
