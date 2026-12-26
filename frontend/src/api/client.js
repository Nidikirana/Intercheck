import mockData from "../../mock/sampleData.json";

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

export { API_BASE };
