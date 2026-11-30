import Badge from "../ui/Badge";
import Card, { CardHeader } from "../ui/Card";
import { formatConfidence, formatDuration } from "../../utils/format";

const ppeLabels = {
  detected: { label: "Detected", variant: "success" },
  missing: { label: "Missing", variant: "danger" },
  uncertain: { label: "Uncertain", variant: "warning" },
};

function PpeBadge({ status }) {
  const value = ppeLabels[status] || ppeLabels.uncertain;
  return <Badge variant={value.variant}>{value.label}</Badge>;
}

function WorkerDetectionPanel({ workers, demoMode }) {
  return (
    <Card>
      <CardHeader
        title="Detected Workers"
        description={demoMode ? "DEMO DATA · Example records only" : "Live worker tracking is not available"}
        action={demoMode && <Badge variant="warning">DEMO DATA</Badge>}
      />
      {workers.length === 0 ? (
        <div className="monitoring-empty">No worker detections available. The live detection service is not connected.</div>
      ) : (
        <div className="table-wrap">
          <table className="data-table monitoring-table">
            <thead>
              <tr><th>Worker</th><th>Camera</th><th>Hardhat</th><th>Safety vest</th><th>Confidence</th><th>Tracking</th></tr>
            </thead>
            <tbody>
              {workers.map((worker) => (
                <tr key={worker.id}>
                  <td className="table-primary">Worker #{worker.id}</td>
                  <td>{worker.cameraId}</td>
                  <td><PpeBadge status={worker.hardhat} /></td>
                  <td><PpeBadge status={worker.vest} /></td>
                  <td>{formatConfidence(worker.confidence)}</td>
                  <td>{formatDuration(worker.durationSeconds)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  );
}

export default WorkerDetectionPanel;
