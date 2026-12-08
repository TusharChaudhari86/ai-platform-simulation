import { BLACK_BOX, PUBLIC_DOOR } from "@/features/flow/lib/layout";

const POINTS = BLACK_BOX.points.map((p) => `${p.x},${p.y}`).join(" ");

/** A small padlock, drawn at (x, y), about 10 by 12. */
export function Lock({ x, y }: { x: number; y: number }) {
  return (
    <g className="lock" transform={`translate(${x}, ${y})`} aria-hidden="true">
      <path d="M2.5 5.5V3.5a2.5 2.5 0 0 1 5 0v2" />
      <rect x={1} y={5.5} width={8} height={6} rx={1.3} />
    </g>
  );
}

/** Hatching shared by the black box and its sealed (caller's view) form. */
export function BlackBoxDefs() {
  return (
    <defs>
      <pattern id="hatch" width={9} height={9} patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
        <line className="hatch-line" x1={0} y1={0} x2={0} y2={9} />
      </pattern>
    </defs>
  );
}

/** Behind the nodes: the part of the platform the caller never sees, outlined and lightly hatched. */
export function BlackBoxArea() {
  return (
    <g className="black-box">
      <polygon points={POINTS} />
      <Lock x={BLACK_BOX.label.x} y={BLACK_BOX.label.y - 10} />
      <text x={BLACK_BOX.label.x + 16} y={BLACK_BOX.label.y}>Black box to the user / app: internal tokens, credentials, policies, endpoints</text>
    </g>
  );
}

/** Caller's view: the black box sealed. Only what crosses APIM's public door is left to see. */
export function BlackBoxSeal() {
  const { x, y } = BLACK_BOX.centre;
  return (
    <g className="black-box-seal">
      <polygon points={POINTS} />
      <Lock x={x - 5} y={y - 52} />
      <text className="seal-title" x={x} y={y - 18}>Black box</text>
      <text x={x} y={y + 8}>The user or app sees only what crosses APIM's door:</text>
      <text x={x} y={y + 28}>its own token going in, and the answer, status and x-correlation-id coming out.</text>
      <text className="seal-faint" x={x} y={y + 54}>No server token, credential, policy or internal endpoint is visible from here.</text>
    </g>
  );
}

/** APIM's public URL, on the edge of the black box. */
export function PublicDoor() {
  return (
    <g className="public-door" transform={`translate(${PUBLIC_DOOR.x}, ${PUBLIC_DOOR.y})`}>
      <rect x={-40} y={-10} width={80} height={20} rx={10} />
      <text x={0} y={4}>public URL</text>
    </g>
  );
}
