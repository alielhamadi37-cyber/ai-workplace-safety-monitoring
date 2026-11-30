import { useState } from "react";
import PageHeading from "../components/common/PageHeading";
import Icon from "../components/common/Icon";
import Alert from "../components/ui/Alert";
import Badge from "../components/ui/Badge";
import Button from "../components/ui/Button";
import Card from "../components/ui/Card";
import Modal from "../components/ui/Modal";
import { useToast } from "../hooks/useToast";
import { initialCameras, loadCameras, saveCameras } from "../services/cameraService";

const blankCamera = { id: "", name: "", location: "" };

function getInitialCameraState() {
  try {
    return { cameras: loadCameras(), error: "" };
  } catch (error) {
    return { cameras: initialCameras, error: error.message || "Could not read the local camera list." };
  }
}

function CamerasPage() {
  const notify = useToast();
  const [cameraState, setCameraState] = useState(getInitialCameraState);
  const { cameras, error: loadError } = cameraState;
  const [editing, setEditing] = useState(null);
  const [form, setForm] = useState(blankCamera);
  const [formOpen, setFormOpen] = useState(false);
  const [deleteTarget, setDeleteTarget] = useState(null);
  const [saving, setSaving] = useState(false);

  function openCreate() {
    setEditing(null);
    setForm(blankCamera);
    setFormOpen(true);
  }

  function openEdit(camera) {
    setEditing(camera);
    setForm({ id: camera.id, name: camera.name, location: camera.location });
    setFormOpen(true);
  }

  function commit(nextCameras, successMessage) {
    setSaving(true);
    try {
      saveCameras(nextCameras);
      setCameraState({ cameras: nextCameras, error: "" });
      setEditing(null);
      setForm(blankCamera);
      setFormOpen(false);
      setDeleteTarget(null);
      notify(successMessage, "success");
    } catch (error) {
      notify(`Could not save camera settings in this browser: ${error.message}`, "error");
    } finally {
      setSaving(false);
    }
  }

  function submitCamera(event) {
    event.preventDefault();
    const id = form.id.trim().toUpperCase();
    const exists = cameras.some((camera) => camera.id.toLowerCase() === id.toLowerCase() && camera.id !== editing?.id);
    if (exists) {
      notify("A camera with this ID already exists.", "warning");
      return;
    }
    const values = { id, name: form.name.trim(), location: form.location.trim() };
    const next = editing
      ? cameras.map((camera) => camera.id === editing.id ? { ...camera, ...values } : camera)
      : [...cameras, { ...values, status: "unverified", lastActivity: null }];
    commit(next, editing ? "Camera details updated in this browser." : "Camera added to this browser's list.");
  }

  function confirmDelete() {
    if (!deleteTarget) return;
    commit(cameras.filter((camera) => camera.id !== deleteTarget.id), "Camera removed from this browser's list.");
  }

  return (
    <>
      <PageHeading
        eyebrow="Site infrastructure"
        title="Camera management"
        description="Maintain a local camera inventory. Connection checks and stream configuration are not available in the backend yet."
        actions={<Button onClick={openCreate}><Icon name="plus" size={16} /> Add camera</Button>}
      />

      <Alert type="info" title="Local-only camera list">
        Camera management endpoints are not present in the current API. This list is stored in this browser only; the initial camera entries are sample placeholders and connection status is unverified.
      </Alert>
      {loadError && <Alert type="danger" title="Saved camera list could not be loaded">{loadError} Showing the built-in sample list instead.</Alert>}

      <div className="row section-spacer" style={{ justifyContent: "space-between" }}>
        <div className="row"><strong>{cameras.length}</strong><span className="muted small-text">camera records</span></div>
        <Badge variant="warning">Unverified connections</Badge>
      </div>
      {cameras.length === 0 ? (
        <Card className="section-spacer"><div className="empty-state">No cameras in this browser list. Add one to get started.</div></Card>
      ) : (
        <div className="content-grid grid-3 section-spacer">
          {cameras.map((camera) => (
            <Card key={camera.id} className="camera-card">
              <div className="camera-card__header">
                <div className="row">
                  <span className="stat-card__icon"><Icon name="cameras" size={18} /></span>
                  <div><div className="camera-card__title">{camera.name}</div><div className="camera-card__id">{camera.id}</div></div>
                </div>
                <Badge variant="neutral">Unverified</Badge>
              </div>
              <div className="camera-card__meta">
                <div className="row"><Icon name="location" size={14} />{camera.location || "Location not set"}</div>
                <div className="row"><Icon name="clock" size={14} />Last activity not reported</div>
              </div>
              <div className="camera-card__footer">
                <button className="icon-button" type="button" aria-label={`Edit ${camera.name}`} onClick={() => openEdit(camera)}><Icon name="edit" size={15} /></button>
                <button className="icon-button" type="button" aria-label={`Delete ${camera.name}`} onClick={() => setDeleteTarget(camera)}><Icon name="trash" size={15} /></button>
              </div>
            </Card>
          ))}
        </div>
      )}

      <Modal open={formOpen} onClose={() => !saving && (setFormOpen(false), setForm(blankCamera), setEditing(null))} title={editing ? "Edit camera" : "Add camera"}>
        <form id="camera-form" className="form-grid" onSubmit={submitCamera}>
          <label className="field"><span className="field__label">Camera ID</span><input className="input" required maxLength={50} value={form.id} disabled={Boolean(editing)} onChange={(event) => setForm((current) => ({ ...current, id: event.target.value }))} placeholder="CAM-04" /></label>
          <label className="field"><span className="field__label">Camera name</span><input className="input" required maxLength={100} value={form.name} onChange={(event) => setForm((current) => ({ ...current, name: event.target.value }))} placeholder="East entrance" /></label>
          <label className="field form-grid__full"><span className="field__label">Location</span><input className="input" maxLength={160} value={form.location} onChange={(event) => setForm((current) => ({ ...current, location: event.target.value }))} placeholder="Building B · Level 2" /></label>
        </form>
        <div className="ui-modal__footer" style={{ padding: "16px 0 0", border: 0 }}>
          <Button variant="secondary" onClick={() => { setFormOpen(false); setForm(blankCamera); setEditing(null); }} disabled={saving}>Cancel</Button>
          <Button type="submit" form="camera-form" loading={saving}>{editing ? "Save changes" : "Add camera"}</Button>
        </div>
      </Modal>

      <Modal
        open={Boolean(deleteTarget)}
        onClose={() => !saving && setDeleteTarget(null)}
        title="Remove camera?"
        footer={<>
          <Button variant="secondary" onClick={() => setDeleteTarget(null)} disabled={saving}>Cancel</Button>
          <Button variant="danger" onClick={confirmDelete} loading={saving}>Remove camera</Button>
        </>}
      >
        <p>Remove <strong>{deleteTarget?.name}</strong> from this browser's camera list? This does not change any camera or backend configuration.</p>
      </Modal>
    </>
  );
}

export default CamerasPage;
