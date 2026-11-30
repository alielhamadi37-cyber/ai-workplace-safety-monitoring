import { Link } from "react-router-dom";
import Badge from "../ui/Badge";
import Card, { CardHeader } from "../ui/Card";
import Icon from "../common/Icon";
import { formatConfidence, formatDate } from "../../utils/format";

function RecentSafetyEvents({ events, demoMode }) {
  return (
    <Card>
      <CardHeader
        title="Recent Safety Events"
        description={demoMode ? "DEMO DATA · Example events only" : "Stored records from the incidents API · not a live feed"}
        action={<Link className="ui-button ui-button--secondary ui-button--small" to="/incidents">View all incidents <Icon name="arrow" size={13} /></Link>}
      />
      {events.length === 0 ? (
        <div className="monitoring-empty">No safety events available for this camera and detection filter.</div>
      ) : (
        <div className="table-wrap">
          <table className="data-table monitoring-table">
            <thead>
              <tr><th>Event ID</th><th>Worker</th><th>Camera</th><th>Violation</th><th>Timestamp</th><th>Confidence</th></tr>
            </thead>
            <tbody>
              {events.map((event) => (
                <tr key={event.id}>
                  <td className="table-primary">{event.id}</td>
                  <td>{event.workerId == null ? "Not recorded" : `Worker #${event.workerId}`}</td>
                  <td>{event.cameraId}</td>
                  <td><Badge variant={event.violationType === "NO_HELMET" ? "danger" : "warning"}>{event.violationType}</Badge></td>
                  <td>{event.isDemo ? event.timestamp : formatDate(event.timestamp)}</td>
                  <td>{formatConfidence(event.confidence)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  );
}

export default RecentSafetyEvents;
