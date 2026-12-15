export type ModelOption = { provider: string; model: string; label: string };
export type ChatMessage = { role: "user" | "assistant"; content: string };
export type SessionSnapshot = {
  id: string;
  provider: string;
  model: string;
  messages: ChatMessage[];
};

export type SessionSummary = {
  id: string;
  provider: string;
  model: string;
  preview: string;
  updated_at: string;
};

export type AgendaTask = {
  id: string;
  nombre: string;
  fecha_inicio: string | null;
  fecha_fin: string | null;
  estado: string | null;
  tipo: string | null;
  area: string | null;
  descripcion: string;
};

export type CreateTaskInput = {
  nombre: string;
  fecha_inicio?: string;
  fecha_fin?: string;
  estado?: string;
  tipo?: string;
  area?: string;
  descripcion?: string;
};

export type AgendaSummary = {
  inicio: string;
  fin: string;
  programadas: number;
  completadas: number;
  pendientes: number;
  vencidas: number;
  porcentaje: number;
  por_dia: { fecha: string; programadas: number; completadas: number }[];
  notas: string[];
  historial_suficiente: boolean;
};

export type HabitStats = {
  completados: number;
  dias: number;
  porcentaje: number;
  racha_actual: number;
  racha_maxima: number;
};

export type Habit = {
  id: string;
  nombre: string;
  descripcion: string;
  frecuencia: string;
  fecha_creacion: string;
  archivado: boolean;
  estadisticas: HabitStats;
};

export type HeatmapCell = { fecha: string; nivel: number };

export type HabitConHeatmap = Habit & {
  actual: number;
  anterior: number;
  heatmap: HeatmapCell[];
};

export type CreateHabitInput = {
  nombre: string;
  descripcion: string;
  frecuencia: string;
};

export type UpdateHabitInput = Partial<CreateHabitInput>;

export type HabitCompletion = {
  habit_id: string;
  fecha: string;
  completado: boolean;
};

export type AnalyticsPeriodo = {
  inicio: string;
  fin: string;
  dias: number;
};

export type TaskAnalytics = {
  periodo: AnalyticsPeriodo;
  programadas: number;
  completadas: number;
  pendientes: number;
  vencidas: number;
  porcentaje: number;
  creadas_registradas: number;
  por_dia: { fecha: string; programadas: number; completadas: number }[];
  por_semana: { semana: string; completadas: number }[];
  comparacion: { actual: number; anterior: number };
  historial_suficiente: boolean;
  notas: string[];
};

export type HabitAnalytics = {
  periodo: AnalyticsPeriodo;
  habitos: HabitConHeatmap[];
  serie: { fecha: string; completados: number }[];
  mejor_dia: { fecha: string; completados: number } | null;
  consistencia: number;
  notas: string[];
};

export type FinanceTransaction = {
  id: string;
  tipo: "gasto" | "ingreso";
  monto_centavos: number;
  moneda: string;
  categoria: string;
  concepto: string;
  descripcion: string;
  fecha: string;
  creado_en: string;
  actualizado_en: string;
  notion_page_id: string | null;
  sync_state: string;
  sync_error: string | null;
  archivado: boolean;
};

export type CreateFinanceInput = {
  tipo: "gasto" | "ingreso";
  monto: string;
  concepto: string;
  fecha?: string;
  categoria?: string;
  descripcion?: string;
};

export type UpdateFinanceInput = Partial<CreateFinanceInput>;

export type FinanceSyncResult = { id: string; concepto: string; sync: string };

export type FinanceImportRow = {
  indice: number;
  fecha: string;
  tipo: "gasto" | "ingreso";
  monto_centavos: number;
  concepto: string;
  concepto_clave: string;
  categoria: string;
  descripcion: string;
  referencia: string;
  sucursal: string;
  saldo: string;
  banco: string;
  cuenta: string;
  origen: string;
  fingerprint: string;
  confianza: number;
  motivo: string;
  seleccionado: boolean;
  estado: string;
  duplicado_de: string | null;
};

export type FinanceImportPreview = {
  metadata: {
    banco: string;
    cuenta: string;
    periodo_desde: string;
    periodo_hasta: string;
    registros_esperados: number | null;
    registros_encontrados: number;
    nombre_archivo: string;
    advertencias: string[];
  };
  movimientos: FinanceImportRow[];
  errores: { fila: number; motivo: string }[];
  resumen: {
    nuevos: number;
    duplicados: number;
    posibles: number;
    errores: number;
  };
};

export type FinanceImportResult = {
  creados: { indice: number | null; movimiento: FinanceTransaction; sync: string }[];
  omitidos: { indice: number | null; motivo: string }[];
  errores: { indice: number | null; motivo: string }[];
};

export type FinanceAnalytics = {
  periodo: AnalyticsPeriodo;
  moneda: string;
  ingresos: number;
  gastos: number;
  neto: number;
  tasa_ahorro: number;
  movimientos: number;
  por_dia: { fecha: string; ingresos: number; gastos: number; neto: number }[];
  por_categoria: { categoria: string; monto: number }[];
  recientes: {
    id: string;
    tipo: string;
    concepto: string;
    categoria: string;
    monto: number;
    fecha: string;
    sync_state: string;
  }[];
  pendientes_sync: number;
  notas: string[];
};

export type DashboardSummary = {
  periodo: { dias: number };
  tareas: TaskAnalytics;
  habitos: HabitAnalytics;
  finanzas: FinanceAnalytics;
};

const configuredApi = new URLSearchParams(window.location.search).get("api");
const defaultApi = import.meta.env.DEV
  ? "http://192.168.3.45:8000/life-os/api/v1"
  : new URL("../api/v1", window.location.href).toString().replace(/\/$/, "");
const API_ROOT = import.meta.env.VITE_API_URL ?? configuredApi ?? defaultApi;

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_ROOT}${path}`, {
      ...init,
      headers: { "Content-Type": "application/json", ...init?.headers },
    });
  } catch {
    throw new Error("No se pudo conectar con Life OS. Comprueba que la API esté activa.");
  }
  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as { detail?: string } | null;
    throw new Error(body?.detail ?? `La solicitud falló (${response.status}).`);
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export const api = {
  models: () => request<ModelOption[]>("/models"),
  sessions: () => request<SessionSummary[]>("/sessions"),
  session: (id: string) => request<SessionSnapshot>(`/sessions/${id}`),
  createSession: (model: ModelOption) =>
    request<{ id: string; provider: string; model: string }>("/sessions", {
      method: "POST",
      body: JSON.stringify({ provider: model.provider, model: model.model }),
    }),
  sendMessage: (id: string, message: string) =>
    request<ChatMessage>(`/sessions/${id}/messages`, {
      method: "POST",
      body: JSON.stringify({ message }),
    }),
  switchModel: (id: string, model: ModelOption) =>
    request<{ provider: string; model: string }>(`/sessions/${id}/model`, {
      method: "POST",
      body: JSON.stringify({ provider: model.provider, model: model.model }),
    }),
  reset: (id: string) => request<void>(`/sessions/${id}/reset`, { method: "POST" }),
  deleteSession: (id: string) => request<void>(`/sessions/${id}`, { method: "DELETE" }),
  today: () => request<AgendaTask[]>("/agenda/today"),
  week: () => request<AgendaTask[]>("/agenda/week"),
  all: () => request<AgendaTask[]>("/agenda/all"),
  createTask: (input: CreateTaskInput) =>
    request<{ message: string }>("/agenda/tasks", {
      method: "POST",
      body: JSON.stringify(input),
    }),
  completeTask: (id: string) =>
    request<{ message: string; task: AgendaTask }>(
      `/agenda/tasks/${encodeURIComponent(id)}/complete`,
      { method: "POST" },
    ),
  moveTask: (id: string, fecha: string) =>
    request<{ message: string; task: AgendaTask }>(
      `/agenda/tasks/${encodeURIComponent(id)}/move`,
      { method: "POST", body: JSON.stringify({ fecha }) },
    ),
  summary: () => request<AgendaSummary>("/agenda/summary"),
  habits: () => request<Habit[]>("/habits"),
  createHabit: (input: CreateHabitInput) =>
    request<Habit>("/habits", {
      method: "POST",
      body: JSON.stringify(input),
    }),
  updateHabit: (id: string, input: UpdateHabitInput) =>
    request<Habit>(`/habits/${encodeURIComponent(id)}`, {
      method: "PATCH",
      body: JSON.stringify(input),
    }),
  deleteHabit: (id: string) =>
    request<void>(`/habits/${encodeURIComponent(id)}`, { method: "DELETE" }),
  setHabitCompletion: (
    id: string,
    input: { fecha: string; completado: boolean },
  ) =>
    request<HabitCompletion>(`/habits/${encodeURIComponent(id)}/completion`, {
      method: "POST",
      body: JSON.stringify(input),
    }),
  analyticsTasks: (dias = 7) =>
    request<TaskAnalytics>(`/analytics/tasks?dias=${dias}`),
  analyticsHabits: (dias = 30) =>
    request<HabitAnalytics>(`/analytics/habits?dias=${dias}`),
  financeTransactions: (
    filtros: {
      tipo?: string;
      categoria?: string;
      fecha_desde?: string;
      fecha_hasta?: string;
      limite?: number;
    } = {},
  ) => {
    const params = new URLSearchParams();
    Object.entries(filtros).forEach(([key, value]) => {
      if (value !== undefined && value !== "") params.set(key, String(value));
    });
    const query = params.toString();
    return request<FinanceTransaction[]>(
      `/finance/transactions${query ? `?${query}` : ""}`,
    );
  },
  getFinanceTransaction: (id: string) =>
    request<FinanceTransaction>(`/finance/transactions/${encodeURIComponent(id)}`),
  createFinanceTransaction: (input: CreateFinanceInput) =>
    request<{ movimiento: FinanceTransaction; sync: string }>(
      "/finance/transactions",
      { method: "POST", body: JSON.stringify(input) },
    ),
  updateFinanceTransaction: (id: string, input: UpdateFinanceInput) =>
    request<{ movimiento: FinanceTransaction; sync: string }>(
      `/finance/transactions/${encodeURIComponent(id)}`,
      { method: "PATCH", body: JSON.stringify(input) },
    ),
  deleteFinanceTransaction: (id: string) =>
    request<{ movimiento: FinanceTransaction; sync: string }>(
      `/finance/transactions/${encodeURIComponent(id)}`,
      { method: "DELETE" },
    ),
  analyzeFinanceImport: (texto: string, nombre_archivo = "") =>
    request<FinanceImportPreview>("/finance/imports/analyze", {
      method: "POST",
      body: JSON.stringify({ texto, nombre_archivo }),
    }),
  importFinanceRows: (filas: FinanceImportRow[]) =>
    request<FinanceImportResult>("/finance/imports", {
      method: "POST",
      body: JSON.stringify({ filas }),
    }),
  retryFinanceSync: () =>
    request<FinanceSyncResult[]>("/finance/sync/retry", { method: "POST" }),
  analyticsFinance: (dias = 30) =>
    request<FinanceAnalytics>(`/analytics/finance?dias=${dias}`),
  dashboardSummary: (dias = 30) =>
    request<DashboardSummary>(`/dashboard/summary?dias=${dias}`),
};
