import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  Background,
  Controls,
  Handle,
  MarkerType,
  MiniMap,
  Position,
  ReactFlow,
  ReactFlowProvider,
  useEdgesState,
  useNodesState,
  useReactFlow,
  type Edge,
  type Node,
  type NodeProps,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import dagre from "dagre";
import {
  Box,
  Code2,
  Eye,
  FileCode2,
  Filter,
  Folder,
  GitFork,
  Maximize2,
  RefreshCw,
  Search,
  ShieldAlert,
  Sparkles,
  X,
  Zap,
} from "lucide-react";
import type { EdgeType, GraphData, GraphEdge, GraphNode, NodeType } from "../types/api";

interface GraphCanvasProps {
  title: string;
  subtitle: string;
  graphData: GraphData;
  mode: "architecture" | "dependencies" | "call-graph";
  onOpenSource: (filePath: string, line?: number) => void;
  onRunImpact: (nodeId: string) => void;
  externalSearch?: string;
}

const NODE_STYLE_META: Record<
  NodeType,
  { color: string; bg: string; border: string; label: string; icon: React.FC<{ className?: string }> }
> = {
  module: {
    color: "var(--cv-node-module)",
    bg: "bg-indigo-500/10",
    border: "border-indigo-500/40",
    label: "MODULE",
    icon: Folder,
  },
  file: {
    color: "var(--cv-node-file)",
    bg: "bg-violet-500/10",
    border: "border-violet-500/40",
    label: "FILE",
    icon: FileCode2,
  },
  class: {
    color: "var(--cv-node-class)",
    bg: "bg-amber-500/10",
    border: "border-amber-500/40",
    label: "CLASS",
    icon: Box,
  },
  function: {
    color: "var(--cv-node-function)",
    bg: "bg-emerald-500/10",
    border: "border-emerald-500/40",
    label: "FUNCTION",
    icon: Code2,
  },
  method: {
    color: "var(--cv-node-method)",
    bg: "bg-cyan-500/10",
    border: "border-cyan-500/40",
    label: "METHOD",
    icon: GitFork,
  },
};

const EDGE_COLORS: Record<EdgeType, string> = {
  IMPORTS: "var(--cv-node-file)",
  DEPENDS_ON: "var(--cv-node-class)",
  CALLS: "var(--cv-node-function)",
  CONTAINS: "var(--cv-edge-contains)",
  INHERITS: "var(--cv-pink)",
};

type CustomNodeData = {
  raw: GraphNode;
  highlighted: boolean;
  dimmed: boolean;
  selectedNode: boolean;
  revealDelay: number;
};

const CustomGraphNode: React.FC<NodeProps<Node<CustomNodeData>>> = ({ data }) => {
  const { raw, highlighted, dimmed, selectedNode } = data;
  const meta = NODE_STYLE_META[raw.type] || NODE_STYLE_META.file;
  const Icon = meta.icon;

  return (
    <div
      className={`cv-graph-node-reveal group min-w-[190px] max-w-[240px] rounded-xl px-3 py-2.5 backdrop-blur-md border transition-all duration-200 hover:-translate-y-0.5 ${
        selectedNode
          ? "border-amber-400/80 ring-2 ring-amber-400/25 shadow-[0_0_28px_rgba(233,180,94,0.28)]"
          : highlighted
          ? "border-violet-400/70 ring-1 ring-violet-400/30"
          : "border-white/[0.10] hover:border-white/[0.28] hover:shadow-[0_14px_30px_rgba(0,0,0,0.5)]"
      } ${dimmed ? "opacity-25" : "opacity-100"}`}
      style={{
        borderLeftWidth: "3px",
        borderLeftColor: meta.color,
        backgroundImage: `linear-gradient(135deg, color-mix(in srgb, ${meta.color} 13%, transparent), rgba(17,16,24,0.82) 58%)`,
        animationDelay: `${data.revealDelay}ms`,
      }}
    >
      <Handle type="target" position={Position.Left} className="!w-2 !h-2 !bg-zinc-500 !border-0 opacity-0 group-hover:opacity-100 transition-opacity" />
      <div className="flex items-center justify-between gap-2 mb-1">
        <span
          className={`inline-flex items-center gap-1 text-[9px] font-mono uppercase px-1.5 py-0.5 rounded ${meta.bg}`}
          style={{ color: meta.color }}
        >
          <Icon className="w-2.5 h-2.5" />
          {meta.label}
        </span>
        {raw.metrics.is_entry_point && (
          <span className="inline-flex items-center gap-0.5 text-[9px] font-mono px-1.5 py-0.5 rounded bg-amber-500/15 text-amber-300 border border-amber-500/30">
            <Zap className="w-2.5 h-2.5" />
            ENTRY
          </span>
        )}
      </div>
      <div className="text-xs font-mono font-semibold text-zinc-100 truncate" title={raw.label}>
        {raw.label}
      </div>
      <div className="text-[10px] font-mono text-zinc-500 truncate mt-0.5" title={raw.file_path}>
        {raw.file_path}:{raw.line_start}
      </div>
      <div className="mt-2 flex items-center gap-1.5 text-[9px] font-mono">
        <span className="rounded-full bg-white/[0.05] px-1.5 py-0.5 text-zinc-400">in {raw.metrics.in_degree}</span>
        <span className="rounded-full bg-white/[0.05] px-1.5 py-0.5 text-zinc-400">out {raw.metrics.out_degree}</span>
      </div>
      <Handle type="source" position={Position.Right} className="!w-2 !h-2 !bg-zinc-500 !border-0 opacity-0 group-hover:opacity-100 transition-opacity" />
    </div>
  );
};

const nodeTypes = { codeNode: CustomGraphNode };

const REVEAL_TYPE_ORDER: Record<string, number> = {
  file: 0,
  module: 1,
  class: 2,
  function: 3,
  method: 4,
};

/** Build-up order: BFS from root files/modules outward, so the graph
 *  materializes foundation-first (like Obsidian's graph settling in),
 *  then edges connect after their endpoints exist. */
function computeRevealRanks(
  nodes: GraphNode[],
  edges: GraphEdge[]
): { ranks: Map<string, number>; step: number } {
  const adjacency = new Map<string, string[]>();
  const indegree = new Map<string, number>(nodes.map((n) => [n.id, 0]));
  for (const e of edges) {
    if (!indegree.has(e.source) || !indegree.has(e.target)) continue;
    adjacency.set(e.source, [...(adjacency.get(e.source) ?? []), e.target]);
    indegree.set(e.target, (indegree.get(e.target) ?? 0) + 1);
  }
  const order = (a: GraphNode, b: GraphNode) =>
    (REVEAL_TYPE_ORDER[a.type] ?? 5) - (REVEAL_TYPE_ORDER[b.type] ?? 5);
  const roots = nodes.filter((n) => (indegree.get(n.id) ?? 0) === 0).sort(order);
  const ranks = new Map<string, number>();
  const queue: string[] = roots.map((n) => n.id);
  let rank = 0;
  while (queue.length > 0) {
    const id = queue.shift() as string;
    if (ranks.has(id)) continue;
    ranks.set(id, rank);
    rank += 1;
    for (const next of adjacency.get(id) ?? []) queue.push(next);
  }
  for (const n of [...nodes].sort(order)) {
    if (!ranks.has(n.id)) ranks.set(n.id, rank++);
  }
  const step = Math.max(4, Math.min(160, Math.floor(6000 / Math.max(1, nodes.length))));
  return { ranks, step };
}

function applyDagreLayout(
  rfNodes: Node<CustomNodeData>[],
  rfEdges: Edge[],
  direction: "LR" | "TB" = "LR"
): Node<CustomNodeData>[] {
  const g = new dagre.graphlib.Graph();
  g.setDefaultEdgeLabel(() => ({}));
  g.setGraph({ rankdir: direction, nodesep: 42, ranksep: 110, marginx: 24, marginy: 24 });

  rfNodes.forEach((n) => {
    g.setNode(n.id, { width: 220, height: 82 });
  });
  rfEdges.forEach((e) => {
    g.setEdge(e.source, e.target);
  });

  dagre.layout(g);

  return rfNodes.map((n) => {
    const pos = g.node(n.id);
    return {
      ...n,
      position: {
        x: (pos?.x ?? 0) - 110,
        y: (pos?.y ?? 0) - 41,
      },
    };
  });
}

const InnerGraphCanvas: React.FC<GraphCanvasProps> = ({
  title,
  subtitle,
  graphData,
  mode,
  onOpenSource,
  onRunImpact,
  externalSearch,
}) => {
  const { fitView, setViewport, getViewport } = useReactFlow();
  const [search, setSearch] = useState("");
  const [direction, setDirection] = useState<"LR" | "TB">("LR");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [isolateSelected, setIsolateSelected] = useState(false);

  const availableNodeTypes = useMemo(() => {
    const set = new Set<NodeType>();
    graphData.nodes.forEach((n) => set.add(n.type));
    return Array.from(set);
  }, [graphData.nodes]);

  const availableEdgeTypes = useMemo(() => {
    const set = new Set<EdgeType>();
    graphData.edges.forEach((e) => set.add(e.type));
    return Array.from(set);
  }, [graphData.edges]);

  const [enabledNodeTypes, setEnabledNodeTypes] = useState<Set<NodeType>>(new Set());
  const [enabledEdgeTypes, setEnabledEdgeTypes] = useState<Set<EdgeType>>(new Set());

  useEffect(() => {
    setEnabledNodeTypes(new Set(availableNodeTypes));
    // In architecture mode, hide module->file CONTAINS if very large, otherwise show all
    const initEdges = new Set(availableEdgeTypes);
    setEnabledEdgeTypes(initEdges);
    setSelectedId(null);
    setIsolateSelected(false);
  }, [availableNodeTypes, availableEdgeTypes, mode]);

  useEffect(() => {
    if (externalSearch !== undefined) {
      setSearch(externalSearch);
    }
  }, [externalSearch]);

  const nodesById = useMemo(() => {
    const m = new Map<string, GraphNode>();
    graphData.nodes.forEach((n) => m.set(n.id, n));
    return m;
  }, [graphData.nodes]);

  // Compute connected neighbors for selected node
  const connectedSet = useMemo(() => {
    const s = new Set<string>();
    if (!selectedId) return s;
    s.add(selectedId);
    graphData.edges.forEach((e) => {
      if (e.source === selectedId) s.add(e.target);
      if (e.target === selectedId) s.add(e.source);
    });
    return s;
  }, [selectedId, graphData.edges]);

  const filteredRaw = useMemo(() => {
    const q = search.trim().toLowerCase();
    let fNodes = graphData.nodes.filter((n) => enabledNodeTypes.has(n.type));

    if (isolateSelected && selectedId) {
      fNodes = fNodes.filter((n) => connectedSet.has(n.id));
    }

    if (q) {
      const matchedIds = new Set(
        fNodes
          .filter(
            (n) =>
              n.label.toLowerCase().includes(q) ||
              n.file_path.toLowerCase().includes(q) ||
              n.name.toLowerCase().includes(q)
          )
          .map((n) => n.id)
      );
      // Include 1-hop neighbors when searching so relationships stay visible
      graphData.edges.forEach((e) => {
        if (matchedIds.has(e.source)) matchedIds.add(e.target);
        if (matchedIds.has(e.target)) matchedIds.add(e.source);
      });
      fNodes = fNodes.filter((n) => matchedIds.has(n.id));
    }

    // Performance safety cap for massive repos (keep top 160 nodes by connectivity)
    if (fNodes.length > 160) {
      fNodes = [...fNodes]
        .sort(
          (a, b) =>
            b.metrics.in_degree + b.metrics.out_degree - (a.metrics.in_degree + a.metrics.out_degree)
        )
        .slice(0, 160);
    }

    const visibleIds = new Set(fNodes.map((n) => n.id));
    const fEdges = graphData.edges.filter(
      (e) =>
        enabledEdgeTypes.has(e.type) &&
        visibleIds.has(e.source) &&
        visibleIds.has(e.target)
    );
    return { fNodes, fEdges };
  }, [graphData, enabledNodeTypes, enabledEdgeTypes, search, isolateSelected, selectedId, connectedSet]);

  const [nodes, setNodes, onNodesChange] = useNodesState<Node<CustomNodeData>>([]);
  const [, , onEdgesChange] = useEdgesState<Edge>([]);
  const [allEdges, setAllEdges] = useState<Edge[]>([]);
  const [edgeReveal, setEdgeReveal] = useState(0);
  const [replayNonce, setReplayNonce] = useState(0);

  // Edges are gated by state, not just CSS: an edge enters the graph only
  // after its endpoints have appeared, in reveal order.
  const graphSignature = useMemo(
    () =>
      filteredRaw.fNodes.map((n) => n.id).join(",") +
      "|" +
      filteredRaw.fEdges.map((e) => e.id).join(","),
    [filteredRaw]
  );

  useEffect(() => {
    const total = filteredRaw.fEdges.length;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      setEdgeReveal(total);
      return;
    }
    setEdgeReveal(0);
    if (!total) return;
    const { step } = computeRevealRanks(filteredRaw.fNodes, filteredRaw.fEdges);
    const startAfter = Math.round(filteredRaw.fNodes.length * step * 0.45);
    const batch = Math.max(1, Math.ceil(total / 70));
    let interval: number | undefined;
    const timeout = window.setTimeout(() => {
      interval = window.setInterval(() => {
        setEdgeReveal((count) => {
          const next = Math.min(total, count + batch);
          if (next >= total && interval) window.clearInterval(interval);
          return next;
        });
      }, 90);
    }, startAfter);
    return () => {
      window.clearTimeout(timeout);
      if (interval) window.clearInterval(interval);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [graphSignature, replayNonce]);

  const edges = useMemo(() => allEdges.slice(0, edgeReveal), [allEdges, edgeReveal]);

  // Director camera: start zoomed in on the first boxes, then follow the
  // reveal centroid while zooming out to the final fit. Any user grab
  // (onMoveStart) cancels the choreography instantly.
  const wrapRef = useRef<HTMLDivElement | null>(null);
  const nodesRef = useRef<Node<CustomNodeData>[]>([]);
  const cameraCancelRef = useRef<(() => void) | null>(null);
  useEffect(() => {
    nodesRef.current = nodes;
  }, [nodes]);

  useEffect(() => {
    const wrap = wrapRef.current;
    if (!wrap) return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    let cancelled = false;
    let raf = 0;
    cameraCancelRef.current = () => {
      cancelled = true;
      cancelAnimationFrame(raf);
    };
    // Cancel only on genuine user gestures — programmatic setViewport must
    // not cancel the choreography (onMoveStart fires for those too).
    const cancelOnGesture = () => cameraCancelRef.current?.();
    wrap.addEventListener("pointerdown", cancelOnGesture);
    wrap.addEventListener("wheel", cancelOnGesture, { passive: true });
    let startTimer = 0;
    let tries = 0;
    const tryStart = () => {
      if (cancelled) return;
      const laid = nodesRef.current;
      const vw = wrap.clientWidth;
      const vh = wrap.clientHeight;
      if ((laid.length < 2 || !vw || !vh) && tries++ < 12) {
        startTimer = window.setTimeout(tryStart, 60);
        return;
      }
      if (cancelled || laid.length < 2 || !vw || !vh) return;
      const { ranks, step } = computeRevealRanks(filteredRaw.fNodes, filteredRaw.fEdges);
      const centers = laid.map((n) => ({
        x: n.position.x + 110,
        y: n.position.y + 41,
        rank: ranks.get(n.id) ?? 0,
      }));
      const maxRank = Math.max(...centers.map((c) => c.rank), 1);
      const minX = Math.min(...centers.map((c) => c.x)) - 150;
      const maxX = Math.max(...centers.map((c) => c.x)) + 150;
      const minY = Math.min(...centers.map((c) => c.y)) - 120;
      const maxY = Math.max(...centers.map((c) => c.y)) + 120;
      const zFit = Math.max(0.12, Math.min(2, Math.min(vw / Math.max(1, maxX - minX), vh / Math.max(1, maxY - minY))));
      const zStart = zFit >= 0.9 ? zFit * 1.3 : 1.0;
      const keyAt = (p: number) => {
        const subset = centers.filter((c) => c.rank <= p * maxRank);
        const list = subset.length ? subset : centers;
        const cx = list.reduce((s, c) => s + c.x, 0) / list.length;
        const cy = list.reduce((s, c) => s + c.y, 0) / list.length;
        const zoom = zStart + (zFit - zStart) * (1 - Math.pow(1 - p, 2));
        return { p, cx, cy, zoom };
      };
      const cur = getViewport();
      const curFrame = {
        p: 0,
        cx: (vw / 2 - cur.x) / cur.zoom,
        cy: (vh / 2 - cur.y) / cur.zoom,
        zoom: cur.zoom,
      };
      const frames = [curFrame, { ...keyAt(0), p: 0.12 }, ...[0.35, 0.7, 1].map(keyAt)];
      const duration = Math.min(9500, Math.max(2600, laid.length * step + 1800));
      const t0 = performance.now();
      const smoother = (t: number) => t * t * t * (t * (t * 6 - 15) + 10);
      const tick = (now: number) => {
        if (cancelled) return;
        const t = Math.min(1, (now - t0) / duration);
        let a = frames[0];
        let b = frames[frames.length - 1];
        for (let i = 0; i < frames.length - 1; i += 1) {
          if (t >= frames[i].p && t <= frames[i + 1].p) {
            a = frames[i];
            b = frames[i + 1];
            break;
          }
        }
        const span = b.p - a.p;
        const e = smoother(span > 0 ? (t - a.p) / span : 1);
        const cx = a.cx + (b.cx - a.cx) * e;
        const cy = a.cy + (b.cy - a.cy) * e;
        const zoom = a.zoom + (b.zoom - a.zoom) * e;
        setViewport({ x: vw / 2 - cx * zoom, y: vh / 2 - cy * zoom, zoom }, { duration: 0 });
        if (t < 1) raf = requestAnimationFrame(tick);
      };
      raf = requestAnimationFrame(tick);
    };
    startTimer = window.setTimeout(tryStart, 30);
    return () => {
      cancelled = true;
      cancelAnimationFrame(raf);
      window.clearTimeout(startTimer);
      wrap.removeEventListener("pointerdown", cancelOnGesture);
      wrap.removeEventListener("wheel", cancelOnGesture);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [graphSignature, replayNonce]);

  useEffect(() => {
    const { ranks, step } = computeRevealRanks(filteredRaw.fNodes, filteredRaw.fEdges);
    const rfNodes: Node<CustomNodeData>[] = filteredRaw.fNodes.map((n) => {
      const isSelected = n.id === selectedId;
      const isNeighbor = selectedId ? connectedSet.has(n.id) : false;
      return {
        id: n.id,
        type: "codeNode",
        position: { x: 0, y: 0 },
        data: {
          raw: n,
          selectedNode: isSelected,
          highlighted: isNeighbor && !isSelected,
          dimmed: Boolean(selectedId) && !isNeighbor && !isolateSelected,
          revealDelay: (ranks.get(n.id) ?? 0) * step,
        },
      };
    });

    const rfEdges: Edge[] = filteredRaw.fEdges.map((e) => {
      const color = EDGE_COLORS[e.type] || "var(--cv-edge-contains)";
      const isActive = selectedId ? e.source === selectedId || e.target === selectedId : true;
      // v2: smoothstep routing, NO edge labels (colour is explained by the
      // legend), dash-flow only on the selected node's own path.
      const flowOnPath = Boolean(selectedId) && isActive && !e.inferred;
      return {
        id: e.id,
        source: e.source,
        target: e.target,
        type: "smoothstep",
        interactionWidth: 16,
        className: flowOnPath ? "cv-graph-edge-reveal v2-edge-flow" : "cv-graph-edge-reveal",
        animated: false,
        style: {
          stroke: color,
          strokeWidth: flowOnPath ? 2.2 : isActive ? 1.4 : 1,
          strokeDasharray: e.inferred || e.type === "CONTAINS" ? "4 5" : undefined,
          opacity: selectedId ? (isActive ? 0.95 : 0.08) : e.type === "CONTAINS" ? 0.3 : 0.55,
        },
        markerEnd: {
          type: MarkerType.ArrowClosed,
          color,
          width: 12,
          height: 12,
        },
      };
    });

    const laidOut = applyDagreLayout(rfNodes, rfEdges, direction);
    setNodes(laidOut);
    const orderedEdges = [...rfEdges].sort((a, b) => {
      const rankOf = (e: Edge) => Math.max(ranks.get(e.source) ?? 0, ranks.get(e.target) ?? 0);
      return rankOf(a) - rankOf(b);
    });
    setAllEdges(orderedEdges);
  }, [filteredRaw, direction, selectedId, connectedSet, isolateSelected, setNodes]);

  const handleFit = useCallback(() => {
    setTimeout(() => fitView({ padding: 0.16, duration: 300 }), 40);
  }, [fitView]);

  const firstFitRef = useRef(true);
  useEffect(() => {
    // The director camera owns the intro and replay (it ends exactly at fit);
    // this effect only refits on layout/mode changes. Reduced-motion users
    // skip the camera, so they still get the initial fit.
    if (firstFitRef.current) {
      firstFitRef.current = false;
      if (!window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    }
    handleFit();
  }, [direction, mode, isolateSelected, handleFit]);

  const selectedNodeObj = selectedId ? nodesById.get(selectedId) || null : null;

  const incomingEdges = useMemo(() => {
    if (!selectedId) return [];
    return graphData.edges
      .filter((e) => e.target === selectedId)
      .map((e) => ({ edge: e, node: nodesById.get(e.source) }))
      .filter((x): x is { edge: GraphEdge; node: GraphNode } => Boolean(x.node));
  }, [selectedId, graphData.edges, nodesById]);

  const outgoingEdges = useMemo(() => {
    if (!selectedId) return [];
    return graphData.edges
      .filter((e) => e.source === selectedId)
      .map((e) => ({ edge: e, node: nodesById.get(e.target) }))
      .filter((x): x is { edge: GraphEdge; node: GraphNode } => Boolean(x.node));
  }, [selectedId, graphData.edges, nodesById]);

  const toggleNodeType = (t: NodeType) => {
    setEnabledNodeTypes((prev) => {
      const next = new Set(prev);
      if (next.has(t)) next.delete(t);
      else next.add(t);
      return next;
    });
  };

  const toggleEdgeType = (t: EdgeType) => {
    setEnabledEdgeTypes((prev) => {
      const next = new Set(prev);
      if (next.has(t)) next.delete(t);
      else next.add(t);
      return next;
    });
  };

  return (
    <div className="h-[calc(100vh-4rem)] flex flex-col bg-clavicule-void">
      {/* Toolbar */}
      <div className="px-5 py-3 border-b border-white/[0.06] bg-clavicule-obsidian flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-sm font-semibold text-white">{title}</h2>
          <p className="text-[11px] text-zinc-400">{subtitle}</p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {/* Search */}
          <div className="relative">
            <Search className="w-3.5 h-3.5 text-zinc-500 absolute left-2.5 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search node or file..."
              className="cv-input min-h-9 w-48 pl-8 pr-3 py-1.5 text-xs"
            />
          </div>

          {/* Node type pills */}
          <div className="cv-tabs flex items-center gap-1 p-1">
            <Filter className="w-3 h-3 text-zinc-500 ml-1 mr-0.5" />
            {availableNodeTypes.map((t) => {
              const active = enabledNodeTypes.has(t);
              const meta = NODE_STYLE_META[t];
              return (
                <button
                  key={t}
                  onClick={() => toggleNodeType(t)}
                  className={`px-2 py-0.5 rounded text-[10px] font-mono uppercase transition-all ${
                    active ? "bg-white/[0.08] text-white" : "text-zinc-600 hover:text-zinc-400"
                  }`}
                  style={active ? { color: meta.color } : undefined}
                >
                  {t}
                </button>
              );
            })}
          </div>

          {/* Edge type pills */}
          <div className="cv-tabs hidden items-center gap-1 p-1 xl:flex">
            {availableEdgeTypes.map((et) => {
              const active = enabledEdgeTypes.has(et);
              return (
                <button
                  key={et}
                  onClick={() => toggleEdgeType(et)}
                  className={`px-2 py-0.5 rounded text-[10px] font-mono transition-all ${
                    active ? "bg-white/[0.08] text-zinc-200" : "text-zinc-600 hover:text-zinc-400"
                  }`}
                >
                  {et}
                </button>
              );
            })}
          </div>

          {selectedId && (
            <button
              onClick={() => setIsolateSelected(!isolateSelected)}
              className={`px-2.5 py-1.5 rounded-lg text-xs font-medium inline-flex items-center gap-1.5 border transition-colors ${
                isolateSelected
                  ? "bg-amber-500/15 border-amber-500/40 text-amber-300"
                  : "bg-clavicule-panel border-white/[0.08] text-zinc-300 hover:border-violet-500/40"
              }`}
            >
              <Eye className="w-3.5 h-3.5" />
              <span>{isolateSelected ? "Showing Isolated" : "Isolate Node"}</span>
            </button>
          )}

          <button
            onClick={() => setReplayNonce((n) => n + 1)} onMouseMove={(event) => { const r = event.currentTarget.getBoundingClientRect(); event.currentTarget.style.transform = `translate(${(((event.clientX - r.left) / r.width - 0.5) * 10).toFixed(1)}px, ${(((event.clientY - r.top) / r.height - 0.5) * 8).toFixed(1)}px)`; }} onMouseLeave={(event) => { event.currentTarget.style.transform = ""; }}
            className="cv-button cv-button-primary min-h-9 rounded-lg px-3 py-1.5 text-xs font-semibold transition-transform duration-150"
            title="Replay the build-up: boxes first, then connections"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            Replot
          </button>

          <button
            onClick={() => setDirection((d) => (d === "LR" ? "TB" : "LR"))}
            className="cv-button cv-button-secondary min-h-9 rounded-lg px-2.5 py-1.5 text-xs font-mono"
          >
            Layout: {direction}
          </button>

          <button
            onClick={handleFit}
            className="cv-icon-button h-9 w-9"
            title="Fit to screen"
          >
            <Maximize2 className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>

      {/* Canvas + Inspector Split */}
      <div className="flex-1 relative flex overflow-hidden">
        <div className="flex-1 relative" ref={wrapRef}>
          <ReactFlow
            key={replayNonce}
            nodes={nodes}
            edges={edges}
            nodeTypes={nodeTypes}
            onNodesChange={onNodesChange}
            onEdgesChange={onEdgesChange}
            onNodeClick={(_, node) => setSelectedId(node.id)}
            onPaneClick={() => {
              setSelectedId(null);
              setIsolateSelected(false);
            }}
            minZoom={0.15}
            maxZoom={2}
            proOptions={{ hideAttribution: true }}
          >
            <Background color="rgba(255,255,255,0.05)" gap={20} size={1} />
            <Controls />
            <MiniMap
              nodeColor={(n) => {
                const raw = (n.data as CustomNodeData | undefined)?.raw;
                return raw ? NODE_STYLE_META[raw.type]?.color || "var(--cv-node-file)" : "var(--cv-node-file)";
              }}
              maskColor="rgba(7, 7, 11, 0.75)"
            />
          </ReactFlow>

          {/* Node-type legend (v2: no edge lines; relationships live in the inspector) */}
          <div className="absolute bottom-4 left-14 z-10 px-3 py-2 rounded-lg bg-clavicule-surface/90 backdrop-blur-md border border-white/[0.08] flex flex-wrap items-center gap-3 text-[10px] font-mono text-zinc-400">
            <span className="text-zinc-500 uppercase tracking-[0.14em]">Node types</span>
            {Object.entries(NODE_STYLE_META).map(([type, meta]) => (
              <span key={type} className="flex items-center gap-1.5">
                <span className="h-2 w-2 rounded-full" style={{ background: meta.color }} />
                {meta.label}
              </span>
            ))}
            <span className="text-zinc-600">click a node for its in/out links</span>
          </div>
        </div>

        {/* Node Inspector Drawer */}
        {selectedNodeObj && (
          <aside className="cv-view-enter w-80 sm:w-96 border-l border-white/[0.08] bg-clavicule-surface flex flex-col overflow-hidden z-20">
            <div className="p-4 border-b border-white/[0.06] flex items-start justify-between gap-2">
              <div className="min-w-0">
                <div className="flex items-center gap-2">
                  <span
                    className="text-[10px] font-mono uppercase px-1.5 py-0.5 rounded bg-white/[0.06]"
                    style={{ color: NODE_STYLE_META[selectedNodeObj.type]?.color }}
                  >
                    {selectedNodeObj.type}
                  </span>
                  {selectedNodeObj.language && (
                    <span className="text-[10px] font-mono text-zinc-500">{selectedNodeObj.language}</span>
                  )}
                </div>
                <h3 className="text-sm font-mono font-semibold text-white mt-1.5 break-all">
                  {selectedNodeObj.label}
                </h3>
                <div className="text-[11px] font-mono text-zinc-400 mt-0.5 break-all">
                  {selectedNodeObj.file_path}:{selectedNodeObj.line_start}
                  {selectedNodeObj.line_end > selectedNodeObj.line_start ? `-${selectedNodeObj.line_end}` : ""}
                </div>
              </div>
              <button
                onClick={() => setSelectedId(null)}
                className="p-1 rounded text-zinc-500 hover:text-white"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <div className="flex-1 overflow-y-auto p-4 space-y-5">
              {/* Action Buttons */}
              <div className="grid grid-cols-2 gap-2">
                <button
                  onClick={() => onOpenSource(selectedNodeObj.file_path, selectedNodeObj.line_start)}
                  className="px-3 py-2 rounded-lg text-xs font-medium bg-violet-600 hover:bg-violet-500 text-white inline-flex items-center justify-center gap-1.5 transition-colors"
                >
                  <Code2 className="w-3.5 h-3.5" />
                  Open Source
                </button>
                <button
                  onClick={() => onRunImpact(selectedNodeObj.id)}
                  className="cv-button cv-button-secondary text-xs text-clavicule-gold"
                >
                  <ShieldAlert className="w-3.5 h-3.5" />
                  Impact Check
                </button>
              </div>

              {selectedNodeObj.signature && (
                <div>
                  <div className="text-[10px] font-mono uppercase text-zinc-500 mb-1">Signature</div>
                  <pre className="p-2.5 rounded-lg bg-clavicule-void border border-white/[0.06] text-[11px] font-mono text-violet-200 overflow-x-auto">
                    {selectedNodeObj.signature}
                  </pre>
                </div>
              )}

              {selectedNodeObj.docstring && (
                <div>
                  <div className="text-[10px] font-mono uppercase text-zinc-500 mb-1">Docstring</div>
                  <div className="p-2.5 rounded-lg bg-clavicule-panel border border-white/[0.06] text-xs text-zinc-300 leading-relaxed">
                    {selectedNodeObj.docstring}
                  </div>
                </div>
              )}

              {/* Metrics - inset stat wells */}
              <div className="grid grid-cols-3 gap-2 text-center">
                <div className="v2-well">
                  <span className="v2-well-k">In-Degree</span>
                  <span className="v2-well-v">{selectedNodeObj.metrics.in_degree}</span>
                </div>
                <div className="v2-well">
                  <span className="v2-well-k">Out-Degree</span>
                  <span className="v2-well-v">{selectedNodeObj.metrics.out_degree}</span>
                </div>
                <div className="v2-well">
                  <span className="v2-well-k">LOC</span>
                  <span className="v2-well-v">{selectedNodeObj.metrics.lines_of_code}</span>
                </div>
              </div>

              {/* Incoming Dependencies */}
              <div>
                <div className="text-[11px] font-mono uppercase text-zinc-400 mb-2">
                  Incoming ({incomingEdges.length})
                </div>
                {incomingEdges.length === 0 ? (
                  <div className="text-xs text-zinc-500">No incoming dependencies detected.</div>
                ) : (
                  <div className="space-y-1.5">
                    {incomingEdges.map(({ edge, node }) => (
                      <button
                        key={edge.id}
                        onClick={() => setSelectedId(node.id)}
                        className="w-full text-left p-2 rounded-lg bg-clavicule-panel border border-white/[0.06] hover:border-violet-500/40 transition-colors flex items-center justify-between gap-2"
                      >
                        <div className="min-w-0">
                          <div className="text-xs font-mono text-zinc-200 truncate">{node.label}</div>
                          <div className="text-[10px] font-mono text-zinc-500 truncate">{node.file_path}</div>
                        </div>
                        <span className="shrink-0 text-[9px] font-mono px-1.5 py-0.5 rounded bg-white/[0.05] text-zinc-300">
                          {edge.type}{edge.inferred ? "*" : ""}
                        </span>
                      </button>
                    ))}
                  </div>
                )}
              </div>

              {/* Outgoing Dependencies */}
              <div>
                <div className="text-[11px] font-mono uppercase text-zinc-400 mb-2">
                  Outgoing ({outgoingEdges.length})
                </div>
                {outgoingEdges.length === 0 ? (
                  <div className="text-xs text-zinc-500">No outgoing dependencies detected.</div>
                ) : (
                  <div className="space-y-1.5">
                    {outgoingEdges.map(({ edge, node }) => (
                      <button
                        key={edge.id}
                        onClick={() => setSelectedId(node.id)}
                        className="w-full text-left p-2 rounded-lg bg-clavicule-panel border border-white/[0.06] hover:border-violet-500/40 transition-colors flex items-center justify-between gap-2"
                      >
                        <div className="min-w-0">
                          <div className="text-xs font-mono text-zinc-200 truncate">{node.label}</div>
                          <div className="text-[10px] font-mono text-zinc-500 truncate">{node.file_path}</div>
                        </div>
                        <span className="shrink-0 text-[9px] font-mono px-1.5 py-0.5 rounded bg-white/[0.05] text-zinc-300">
                          {edge.type}{edge.inferred ? "*" : ""}
                        </span>
                      </button>
                    ))}
                  </div>
                )}
              </div>

              <div className="text-[10px] text-zinc-500 flex items-center gap-1.5 pt-2 border-t border-white/[0.06]">
                <Sparkles className="w-3 h-3 text-violet-400" />
                <span>Edges marked with * are inferred via static name resolution.</span>
              </div>
            </div>
          </aside>
        )}
      </div>
    </div>
  );
};

export const GraphCanvas: React.FC<GraphCanvasProps> = (props) => (
  <ReactFlowProvider>
    <InnerGraphCanvas {...props} />
  </ReactFlowProvider>
);
