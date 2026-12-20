const storageKey = "siteguard.cameras";

export const initialCameras = [];

export function loadCameraInventory() {
  const stored = window.localStorage.getItem(storageKey);
  if (stored === null) return { cameras: initialCameras };
  const cameras = JSON.parse(stored);
  if (!Array.isArray(cameras)) throw new Error("Saved camera configuration is invalid.");
  return { cameras };
}

export function loadCameras() {
  return loadCameraInventory().cameras;
}

export function saveCameras(cameras) {
  window.localStorage.setItem(storageKey, JSON.stringify(cameras));
}
