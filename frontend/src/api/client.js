import mockData from "../../mock/sampleData.json";
import mockPrescriptionParse from "../../mock/prescriptionParse.json";

const API_BASE = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";

export async function searchMedicines(query, { useMock = false } = {}) {
  const q = query.trim();
  if (!q) return [];
  if (useMock) {
    return mockData.search_results.filter(
      (item) =>
        item.brand.toLowerCase().includes(q.toLowerCase()) ||
        item.ingredients.some((i) => i.toLowerCase().includes(q.toLowerCase()))
    );
  }
  const url = `${API_BASE}/api/medicines/search?q=${encodeURIComponent(q)}&limit=12`;
  const res = await fetch(url);
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Search failed (${res.status})`);
  }
  return res.json();
}

export async function checkInteractions(medicines, { useMock = false } = {}) {
  if (useMock) {
    return mockData.check_response;
  }
  const res = await fetch(`${API_BASE}/api/check`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ medicines }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Interaction check failed (${res.status})`);
  }
  return res.json();
}

export async function fetchMetrics({ useMock = false } = {}) {
  if (useMock) {
    return mockData.metrics;
  }
  const res = await fetch(`${API_BASE}/api/metrics`);
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Failed to load metrics (${res.status})`);
  }
  return res.json();
}

export class PrescriptionApiError extends Error {
  constructor(code, message) {
    super(message);
    this.name = "PrescriptionApiError";
    this.code = code;
  }
}

export async function parsePrescription(file, { useMock = false } = {}) {
  if (useMock) {
    return { ...mockPrescriptionParse, _mock: true };
  }

  const formData = new FormData();
  formData.append("file", file);

  let res;
  try {
    res = await fetch(`${API_BASE}/api/prescription/parse`, {
      method: "POST",
      body: formData,
    });
  } catch {
    // API is not running / unreachable: return clearly labelled demo data mock
    return { ...mockPrescriptionParse, _mock: true };
  }

  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    const detail = String(err.detail || "").toLowerCase();
    if (res.status === 413) {
      throw new PrescriptionApiError("file_too_large", err.detail || "File is too large.");
    }
    if (res.status === 415) {
      throw new PrescriptionApiError("wrong_type", err.detail || "Unsupported file type.");
    }
    if (res.status === 503) {
      throw new PrescriptionApiError("server_unavailable", err.detail || "OCR service unavailable.");
    }
    if (res.status === 422) {
      if (detail.includes("no medicine")) {
        throw new PrescriptionApiError("no_medicines", err.detail || "No medicine names found.");
      }
      throw new PrescriptionApiError("unreadable", err.detail || "Could not read image.");
    }
    throw new PrescriptionApiError("unreadable", err.detail || `Upload failed (${res.status}).`);
  }

  return res.json();
}

export { API_BASE };
