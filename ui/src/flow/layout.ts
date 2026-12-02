import type { NodeId, Step } from "@/types";

export interface Point {
  x: number;
  y: number;
}

export interface NodeBox extends Point {
  id: NodeId;
  w: number;
  h: number;
  label: string;
  sub: string;
  icon: string;
}

export const VIEW = { w: 1120, h: 540 };

/** Centre and size of every node on the canvas. */
export const NODES: Record<NodeId, NodeBox> = {
  user: { id: "user", x: 85, y: 330, w: 120, h: 72, label: "User", sub: "browser", icon: "principal" },
  frontend: { id: "frontend", x: 285, y: 330, w: 160, h: 72, label: "Frontend", sub: "ai-platform-poc", icon: "app-service" },
  entra: { id: "entra", x: 420, y: 80, w: 196, h: 72, label: "Microsoft Entra ID", sub: "issues every token", icon: "entra-app" },
  apim: { id: "apim", x: 560, y: 345, w: 180, h: 236, label: "APIM", sub: "the only door", icon: "apim" },
  gateway: { id: "gateway", x: 815, y: 250, w: 160, h: 72, label: "mcp-gateway", sub: "Envoy", icon: "gateway" },
  server: { id: "server", x: 1025, y: 250, w: 140, h: 72, label: "MCP server", sub: "echo", icon: "function" },
  openai: { id: "openai", x: 815, y: 440, w: 160, h: 72, label: "Azure OpenAI", sub: "model", icon: "ai" },
};

export const EDGES: [NodeId, NodeId][] = [
  ["user", "frontend"],
  ["frontend", "entra"],
  ["frontend", "apim"],
  ["apim", "entra"],
  ["apim", "gateway"],
  ["gateway", "server"],
  ["apim", "openai"],
];

export const ZONES = [
  { label: "Client side", x: 12, y: 262, w: 366, h: 136 },
  { label: "Private network, reachable only through APIM", x: 716, y: 182, w: 392, h: 322 },
];

export const edgeKey = (a: NodeId, b: NodeId): string => [a, b].sort().join("~");

/** Where the line from one node's centre towards another leaves the node's box. */
export function exitPoint(from: NodeBox, to: Point): Point {
  const dx = to.x - from.x;
  const dy = to.y - from.y;
  if (dx === 0 && dy === 0) return { x: from.x, y: from.y };
  const scale = Math.min(dx === 0 ? Infinity : from.w / 2 / Math.abs(dx), dy === 0 ? Infinity : from.h / 2 / Math.abs(dy));
  return { x: from.x + dx * scale, y: from.y + dy * scale };
}

/** The visible line between two nodes: from box edge to box edge. */
export function edgeLine(a: NodeId, b: NodeId): [Point, Point] {
  return [exitPoint(NODES[a], NODES[b]), exitPoint(NODES[b], NODES[a])];
}

/** Position at t (0..1) along a path of nodes; every hop takes the same share of t. */
export function pointOnPath(path: NodeId[], t: number): Point {
  const first = path[0];
  if (first === undefined) return { x: 0, y: 0 };
  const hops = path.length - 1;
  if (hops < 1) return { x: NODES[first].x, y: NODES[first].y };
  const clamped = Math.min(Math.max(t, 0), 1) * hops;
  const hop = Math.min(Math.floor(clamped), hops - 1);
  const [from, to] = edgeLine(path[hop] as NodeId, path[hop + 1] as NodeId);
  const local = clamped - hop;
  return { x: from.x + (to.x - from.x) * local, y: from.y + (to.y - from.y) * local };
}

/** What travels when a step carries no token. */
export function payloadLabel(step: Step): string {
  if (step.outcome === "fail") return step.id;
  const last = step.path[step.path.length - 1];
  if (last === "user") return "result";
  return last === "frontend" ? "response" : "request";
}
