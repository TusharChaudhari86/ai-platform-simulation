import { type Bar, formatNumber } from "@/features/usage/lib/format";

interface Props {
  title: string;
  bars: Bar[];
  unit: string;
  empty: string;
}

/** Magnitudes of one measure as horizontal bars, one hue; the value is printed beside each bar. */
export function BarList({ title, bars, unit, empty }: Props) {
  return (
    <section className="panel">
      <h3>{title}</h3>
      {bars.length === 0 ? (
        <p className="faint small-text">{empty}</p>
      ) : (
        <ul className="bars" aria-label={title}>
          {bars.map((bar) => (
            <li key={bar.label} title={`${bar.label}: ${bar.value.toLocaleString()} ${unit}`}>
              <span className="bar-label ellipsis">{bar.label}</span>
              <span className="bar-track">
                <span className="bar-fill" style={{ width: `${Math.max(bar.share * 100, 2)}%` }} />
              </span>
              <span className="bar-value mono">{formatNumber(bar.value)}</span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
