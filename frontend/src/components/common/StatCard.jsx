import Card from "../ui/Card";
import Icon from "./Icon";

function StatCard({ label, value, note, icon, variant = "primary" }) {
  return (
    <Card className={`stat-card ${variant !== "primary" ? `stat-card--${variant}` : ""}`}>
      <div>
        <div className="stat-card__label">{label}</div>
        <div className="stat-card__value">{value}</div>
        {note && <div className="stat-card__note">{note}</div>}
      </div>
      <span className="stat-card__icon"><Icon name={icon} size={18} /></span>
    </Card>
  );
}

export default StatCard;
