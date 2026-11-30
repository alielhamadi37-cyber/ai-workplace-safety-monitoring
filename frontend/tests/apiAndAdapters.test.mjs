import test from "node:test";
import assert from "node:assert/strict";

import { apiRequest } from "../src/services/api.js";
import { adaptProcessingMonitoringStats } from "../src/services/monitoringService.js";

test("apiRequest does not force application/json Content-Type on FormData uploads", async () => {
  const originalFetch = globalThis.fetch;
  let capturedHeaders = null;

  globalThis.fetch = async (_url, options) => {
    capturedHeaders = options.headers;
    return new Response(JSON.stringify({ ok: true }), { status: 200 });
  };

  try {
    const formData = new FormData();
    formData.append("camera_id", "CAM-01");
    await apiRequest("/processing/jobs", { method: "POST", body: formData });
    assert.equal(capturedHeaders["Content-Type"], undefined);
    assert.equal(capturedHeaders.Accept, "application/json");

    await apiRequest("/incidents/", {
      method: "POST",
      body: JSON.stringify({ event_id: "e1" }),
    });
    assert.equal(capturedHeaders["Content-Type"], "application/json");
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("adaptProcessingMonitoringStats keeps UNKNOWN separate from COMPLIANT and preserves mock flag", () => {
  const job = {
    job_id: "job-1",
    status: "COMPLETED",
    model_id: "EXP04",
    model_version: "1.0.0",
    processing_fps: 5,
    is_mock: true,
    inference_mode: "mock",
    summary_stats: {
      processed_frames: 20,
      worker_observations: 10,
      track_ids: [1, 2],
      compliant_observations: 3,
      unknown_observations: 5,
      suspected_violation_observations: 2,
      suspected_incidents_count: 1,
      confirmed_violations_count: 0,
      throughput_fps: 7.94,
    },
  };

  const adapted = adaptProcessingMonitoringStats(job, null, [], null);
  assert.equal(adapted.processedFrames, 20);
  assert.equal(adapted.workerObservations, 10);
  assert.equal(adapted.sessionTrackCount, 2);
  assert.equal(adapted.compliantObservations, 3);
  assert.equal(adapted.unknownObservations, 5);
  assert.equal(adapted.suspectedViolationObservations, 2);
  assert.equal(adapted.confirmedViolations, 0);
  assert.equal(adapted.isMock, true);
});
