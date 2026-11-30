import Card, { CardHeader } from "../ui/Card";

export function TrendChart({ title, description, data, emptyMessage }) {
  const max = Math.max(...data.map((point) => point.value), 1);
  const points = data.map((point, index) => {
    const x = data.length <= 1 ? 50 : 8 + (index / (data.length - 1)) * 84;
    const y = 76 - (point.value / max) * 62;
    return { ...point, x, y };
  });
  const line = points.map((point) => `${point.x},${point.y}`).join(" ");
  const area = points.length ? `8,80 ${line} 92,80` : "";

  return (
    <Card>
      <CardHeader title={title} description={description} />
      {data.length === 0 ? (
        <div className="empty-state">{emptyMessage || "No chart data available."}</div>
      ) : (
        <div className="chart-area">
          <svg className="trend-chart" viewBox="0 0 100 90" preserveAspectRatio="none" role="img" aria-label={title}>
            {[16, 36, 56, 76].map((y) => <line key={y} className="chart-grid-line" x1="7" x2="93" y1={y} y2={y} />)}
            <polygon className="chart-area-fill" points={area} />
            <polyline className="chart-line" points={line} />
            {points.map((point) => <circle key={point.label} className="chart-point" cx={point.x} cy={point.y} r="1.7" />)}
          </svg>
          <div className="chart-labels" style={{ display: "flex", justifyContent: "space-between", color: "var(--color-text-secondary)", fontSize: 10 }}>
            {points.map((point) => <span key={point.label}>{point.label}</span>)}
          </div>
        </div>
      )}
    </Card>
  );
}

export function BarChart({ title, description, items, emptyMessage }) {
  const max = Math.max(...items.map((item) => item.value), 1);
  const variants = ["", "bar-fill--danger", "bar-fill--info", "bar-fill--success"];
  return (
    <Card>
      <CardHeader title={title} description={description} />
      {items.length === 0 ? (
        <div className="empty-state">{emptyMessage || "No chart data available."}</div>
      ) : (
        <div className="bar-list">
          {items.map((item, index) => (
            <div key={item.label}>
              <div className="bar-item__top">
                <span>{item.label}</span>
                <strong>{item.value}</strong>
              </div>
              <div className="bar-track" aria-label={`${item.label}: ${item.value}`}>
                <div
                  className={`bar-fill ${variants[index % variants.length]}`}
                  style={{ width: `${Math.max((item.value / max) * 100, item.value > 0 ? 2 : 0)}%` }}
                />
              </div>
            </div>
          ))}
        </div>
      )}
    </Card>
  );
}
