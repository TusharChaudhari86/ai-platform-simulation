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

export const VIEW = { w: 1260, h: 580 };

/** Centre and size of every node on the canvas. */
export const NODES: Record<NodeId, NodeBox> = {
  user: { id: "user", x: 75, y: 380, w: 120, h: 72, label: "User", sub: "browser", icon: "principal" },
  frontend: { id: "frontend", x: 255, y: 380, w: 160, h: 72, label: "Frontend", sub: "ai-platform-poc", icon: "app-service" },
  entra: { id: "entra", x: 610, y: 70, w: 196, h: 72, label: "Microsoft Entra ID", sub: "issues every token", icon: "entra-app" },
  apim: { id: "apim", x: 520, y: 395, w: 180, h: 236, label: "APIM", sub: "the only door", icon: "apim" },
  gateway: { id: "gateway", x: 810, y: 395, w: 200, h: 236, label: "mcp-gateway", sub: "governance on AKS", icon: "gateway" },
  keyvault: { id: "keyvault", x: 870, y: 70, w: 160, h: 72, label: "Key Vault", sub: "server credentials", icon: "key-vault" },
  audit: { id: "audit", x: 1095, y: 70, w: 180, h: 72, label: "Event Hubs", sub: "audit records", icon: "event-hub" },
  server: { id: "server", x: 1120, y: 320, w: 170, h: 72, label: "platform-tools", sub: "internal MCP server", icon: "function" },
  openai: { id: "openai", x: 1120, y: 470, w: 170, h: 72, label: "Azure OpenAI", sub: "model", icon: "ai" },
};

export const EDGES: [NodeId, NodeId][] = [
  ["user", "frontend"],
  ["frontend", "entra"],
  ["frontend", "apim"],
  ["apim", "entra"],
  ["apim", "gateway"],
  ["gateway", "entra"],
  ["gateway", "keyvault"],
  ["gateway", "audit"],
  ["gateway", "server"],
  ["gateway", "openai"],
];

export const ZONES = [
  { label: "Client side: visible to the user / app", x: 6, y: 312, w: 346, h: 136 },
  { label: "AKS, reachable only through APIM", x: 696, y: 232, w: 552, h: 304 },
];

/**
 * Everything the caller (user or app) cannot see: APIM's insides and the token swap, AKS,
 * Key Vault and Event Hubs. Entra stays outside (the user meets it at sign-in), so the
 * shape steps down around it and slants along the sign-in line. Its left edge is APIM's public door.
 */
export const BLACK_BOX = {
  points: [
    { x: 420, y: 268 },
    { x: 566, y: 122 },
    { x: 738, y: 122 },
    { x: 738, y: 18 },
    { x: 1252, y: 18 },
    { x: 1252, y: 566 },
    { x: 420, y: 566 },
  ] as Point[],
  label: { x: 438, y: 558 },
  centre: { x: 900, y: 300 },
};

/** Where the front token is replaced: halfway along the line from APIM to mcp-gateway. */
export const SWAP_POINT: Point = (() => {
  const [apimExit, gatewayEntry] = edgeLine("apim", "gateway");
  return { x: (apimExit.x + gatewayEntry.x) / 2, y: (apimExit.y + gatewayEntry.y) / 2 };
})();

/** APIM's public URL: the only part of the platform a caller can reach. */
export const PUBLIC_DOOR: Point = { x: 383, y: 360 };

const CALLER_SIDE: NodeId[] = ["user", "frontend"];

/** Can an outside caller see this hop or step at all? Only if it starts or ends on their side. */
export function callerSees(path: readonly NodeId[]): boolean {
  return path.some((id) => CALLER_SIDE.includes(id));
}

/** Ray casting: is this point inside the black box? */
export function insideBlackBox(point: Point): boolean {
  const corners = BLACK_BOX.points;
  let inside = false;
  for (let i = 0, j = corners.length - 1; i < corners.length; j = i++) {
    const a = corners[i] as Point;
    const b = corners[j] as Point;
    if (a.y > point.y !== b.y > point.y && point.x < ((b.x - a.x) * (point.y - a.y)) / (b.y - a.y) + a.x) inside = !inside;
  }
  return inside;
}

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
  if (last === "keyvault") return "key request";
  return last === "frontend" ? "response" : "request";
}
