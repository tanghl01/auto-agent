import type { ApiModelCatalog, DashboardStatus, FileContentResponse, FileListResponse, ProjectInsights, ProjectStatus, RunRequest, TaskStatus } from './types';

const trimSlash = (value: string) => value.replace(/\/+$/, '');
const API_BASE = trimSlash((import.meta.env.VITE_API_BASE_URL as string | undefined) || window.location.origin);
export const WS_BASE = trimSlash((import.meta.env.VITE_WS_BASE_URL as string | undefined) || API_BASE.replace(/^http/, 'ws'));

async function getJson<T>(path: string): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`);
  if (!res.ok) {
    throw new Error(`${res.status} ${res.statusText}`);
  }
  return res.json();
}

export const api = {
  base: API_BASE,
  getProjects: () => getJson<{ projects: ProjectStatus[] }>('/api/projects'),
  getProject: (id: string) => getJson<ProjectStatus>(`/api/projects/${id}`),
  getProjectInsights: (id: string) => getJson<ProjectInsights>(`/api/projects/${id}/insights`),
  getStatus: () => getJson<DashboardStatus>('/api/status'),
  getResources: () => getJson<DashboardStatus['resources']>('/api/resources'),
  getTasks: () => getJson<{ tasks: TaskStatus[] }>('/api/tasks'),
  getTask: (id: string) => getJson<TaskStatus>(`/api/tasks/${id}`),
  getModels: () => getJson<ApiModelCatalog>('/api/models'),
  runProject: async (payload: RunRequest) => {
    const res = await fetch(`${API_BASE}/api/run`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      const error = await res.json().catch(() => null);
      throw new Error(typeof error?.detail === 'string' ? error.detail : `${res.status} ${res.statusText}`);
    }
    return res.json() as Promise<{ task_id: string; status: string; project_name: string }>;
  },
  resumeTask: async (id: string) => {
    const res = await fetch(`${API_BASE}/api/tasks/${id}/resume`, { method: 'POST' });
    if (!res.ok) {
      const error = await res.json();
      throw new Error(error.detail || res.statusText);
    }
    return res.json() as Promise<{ task_id: string; status: string; project_name: string }>;
  },
  listFiles: (projectId: string, path = '') => getJson<FileListResponse>(`/api/files/${projectId}?path=${encodeURIComponent(path)}`),
  getFileContent: (projectId: string, path: string) => getJson<FileContentResponse>(`/api/files/${projectId}/content?path=${encodeURIComponent(path)}`),
  fileDownloadUrl: (projectId: string, path: string) => `${API_BASE}/api/files/${projectId}/download?path=${encodeURIComponent(path)}`,
  pdfUrl: (projectId: string, path: string) => `${API_BASE}/api/files/${projectId}/pdf?path=${encodeURIComponent(path)}`,
};
