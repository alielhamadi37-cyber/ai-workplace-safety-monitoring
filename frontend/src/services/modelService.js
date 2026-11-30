import { apiRequest } from "./api";

export function getModelInfo() {
  return apiRequest("/model/info");
}

export function getModelHealth() {
  return apiRequest("/model/health");
}
