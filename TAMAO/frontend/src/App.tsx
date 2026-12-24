import {
  Activity,
  ArrowUp,
  BarChart3,
  CalendarDays,
  Check,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  CircleHelp,
  Clock3,
  Flame,
  Inbox,
  LayoutDashboard,
  LoaderCircle,
  MessageCircle,
  Moon,
  Plus,
  RefreshCw,
  Search,
  Settings2,
  Sparkles,
  Sun,
  Target,
  Trash2,
  TrendingUp,
  Upload,
  Wallet,
  X,
} from "lucide-react";
import type {
  ChangeEvent,
  DragEvent,
  FormEvent,
  KeyboardEvent,
  RefObject,
} from "react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  api,
  type AgendaSummary,
  type AgendaTask,
  type ChatMessage,
  type CreateFinanceInput,
  type DashboardSummary,
  type FinanceAnalytics,
  type FinanceImportPreview,
  type FinanceImportRow,
  type FinanceTransaction,
  type Habit,
  type HabitAnalytics,
  type ModelOption,
  type SessionSummary,
  type TaskAnalytics,
  type UpdateFinanceInput,
} from "./api";

type Page =
  | "chat"
  | "settings"
  | "today"
  | "week"
  | "capture"
  | "finance"
  | "habits"
  | "analytics";
type NavigationItem = {
  id: Page;
  label: string;
  icon: typeof MessageCircle;
};

const navigation: NavigationItem[] = [
  { id: "week", label: "Inicio", icon: LayoutDashboard },
  { id: "today", label: "Hoy", icon: CalendarDays },
  { id: "capture", label: "Capturar", icon: Inbox },
  { id: "chat", label: "Chat", icon: MessageCircle },
  { id: "finance", label: "Finanzas", icon: Wallet },
  { id: "habits", label: "Hábitos", icon: Flame },
  { id: "analytics", label: "Analítica", icon: BarChart3 },
];
const sessionStorageKey = "tamao.session_id";
const themeStorageKey = "tamao.theme";
type Theme = "light" | "dark";
const TIPOS_TAREA = ["Tarea", "Evento", "Nota", "Evaluación"];
const AREAS_TAREA = ["Personal", "Académica"];
const ESTADOS_TAREA = ["Pendiente", "En proceso", "Completado"];
const CATEGORIAS_FINANZAS = [
  "Comida",
  "Transporte",
  "Hogar",
  "Entretenimiento",
  "Salud",
  "Educación",
  "Otros",
  "Sueldo",
  "Freelance",
];

function capitalize(value: string) {
  return value.charAt(0).toUpperCase() + value.slice(1);
}

function greeting() {
  const hour = new Date().getHours();
  if (hour < 12) return "Buenos días Polvnco";
  if (hour < 19) return "Buenas tardes Polvnco";
  return "Buenas noches Polvnco";
}

function parseAgendaDate(value: string | null): Date | null {
  if (!value) return null;
  const soloFecha = /^\d{4}-\d{2}-\d{2}$/.test(value);
  const fecha = new Date(soloFecha ? `${value}T00:00:00` : value);
  return Number.isNaN(fecha.getTime()) ? null : fecha;
}

function dateKey(date: Date) {
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

function addDays(date: Date, amount: number) {
  const result = new Date(date);
  result.setDate(result.getDate() + amount);
  return result;
}

function formatHour(date: Date) {
  return date.toLocaleTimeString("es-MX", {
    hour: "2-digit",
    minute: "2-digit",
  });
}

function taskSchedule(task: AgendaTask) {
  const start = parseAgendaDate(task.fecha_inicio);
  if (!start) return "Sin fecha";
  if (!task.fecha_inicio?.includes("T")) return "Todo el día";

  const startText = formatHour(start);
  const end = parseAgendaDate(task.fecha_fin);
  if (!end) return startText;
  return `${startText} – ${formatHour(end)}`;
}

function statusClass(status: string | null) {
  const value = (status ?? "").toLowerCase();
  if (value.includes("complet")) return "done";
  if (value.includes("proceso")) return "progress";
  return "pending";
}

function taskKey(task: AgendaTask) {
  return task.id || task.nombre;
}

function isCompleted(task: AgendaTask) {
  return statusClass(task.estado) === "done";
}

function sameDay(value: string | null, key: string) {
  return !!value && value.slice(0, 10) === key;
}

function shortDate(value: string) {
  return new Date(`${value.slice(0, 10)}T00:00:00`).toLocaleDateString("es-MX", {
    day: "numeric",
    month: "short",
  });
}

function taskDay(value: string) {
  const fecha = new Date(`${value.slice(0, 10)}T00:00:00`);
  const dia = fecha.toLocaleDateString("es-MX", { weekday: "long" });
  return `${capitalize(dia)} ${shortDate(value)}`;
}

function shortWeekday(value: string) {
  return new Date(`${value.slice(0, 10)}T00:00:00`)
    .toLocaleDateString("es-MX", { weekday: "short" })
    .replace(".", "");
}

function money(value: number) {
  return new Intl.NumberFormat("es-MX", {
    style: "currency",
    currency: "MXN",
  }).format(value);
}

export default function App() {
  const [page, setPage] = useState<Page>("week");
  const [models, setModels] = useState<ModelOption[]>([]);
  const [model, setModel] = useState<ModelOption | null>(null);
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [booting, setBooting] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [paletteQuery, setPaletteQuery] = useState("");
  const [sessionSummaries, setSessionSummaries] = useState<SessionSummary[]>([]);
  const [paletteLoading, setPaletteLoading] = useState(false);
  const paletteInputRef = useRef<HTMLInputElement | null>(null);
  const agenda = useAgendaData();
  const [theme, setTheme] = useState<Theme>(() => {
    try {
      return localStorage.getItem(themeStorageKey) === "dark" ? "dark" : "light";
    } catch {
      return "light";
    }
  });

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    try {
      localStorage.setItem(themeStorageKey, theme);
    } catch {}
    document
      .querySelector('meta[name="theme-color"]')
      ?.setAttribute("content", theme === "dark" ? "#0b0b0d" : "#ffffff");
  }, [theme]);

  const initialize = useCallback(async () => {
    setBooting(true);
    setError(null);

    try {
      const availableModels = await api.models();
      setModels(availableModels);

      const savedSessionId = localStorage.getItem(sessionStorageKey);
      if (savedSessionId) {
        try {
          const session = await api.session(savedSessionId);
          setSessionId(session.id);
          setMessages(session.messages);
          setModel(
            availableModels.find(
              (item) =>
                item.provider === session.provider && item.model === session.model,
            ) ?? {
              provider: session.provider,
              model: session.model,
              label: `${session.provider} · ${session.model}`,
            },
          );
          return;
        } catch {
          localStorage.removeItem(sessionStorageKey);
        }
      }

      const defaultModel = availableModels[0];
      if (!defaultModel) {
        throw new Error("La API no devolvió modelos disponibles.");
      }

      const session = await api.createSession(defaultModel);
      localStorage.setItem(sessionStorageKey, session.id);
      setSessionId(session.id);
      setModel(defaultModel);
      setMessages([]);
    } catch (cause) {
      setError(
        cause instanceof Error ? cause.message : "No se pudo iniciar TAMAO.",
      );
    } finally {
      setBooting(false);
    }
  }, []);

  useEffect(() => {
    void initialize();
  }, [initialize]);

  useEffect(() => {
    const atajo = (event: globalThis.KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setPaletteOpen((abierta) => !abierta);
      }
      if (event.key === "Escape") setPaletteOpen(false);
    };
    window.addEventListener("keydown", atajo);
    return () => window.removeEventListener("keydown", atajo);
  }, []);

  useEffect(() => {
    if (!paletteOpen) return;
    setPaletteLoading(true);
    api
      .sessions()
      .then(setSessionSummaries)
      .catch(() => setSessionSummaries([]))
      .finally(() => setPaletteLoading(false));
    const temporizador = window.setTimeout(
      () => paletteInputRef.current?.focus(),
      0,
    );
    return () => window.clearTimeout(temporizador);
  }, [paletteOpen]);

  const sendMessage = async () => {
    const content = draft.trim();
    if (!content || !sessionId || busy) return;

    setDraft("");
    setError(null);
    setMessages((current) => [...current, { role: "user", content }]);
    setBusy(true);

    try {
      const answer = await api.sendMessage(sessionId, content);
      setMessages((current) => [...current, answer]);
    } catch (cause) {
      setError(
        cause instanceof Error ? cause.message : "No se pudo enviar el mensaje.",
      );
    } finally {
      setBusy(false);
    }
  };

  const resetConversation = async () => {
    if (!sessionId || busy) return;

    setBusy(true);
    setError(null);
    try {
      await api.reset(sessionId);
      setMessages([]);
    } catch (cause) {
      setError(
        cause instanceof Error
          ? cause.message
          : "No se pudo limpiar la conversación.",
      );
    } finally {
      setBusy(false);
    }
  };

  const startNewConversation = async () => {
    if (!model || busy) return;

    setBusy(true);
    setError(null);
    try {
      if (sessionId) await api.deleteSession(sessionId);
      const session = await api.createSession(model);
      localStorage.setItem(sessionStorageKey, session.id);
      setSessionId(session.id);
      setMessages([]);
      setPage("chat");
    } catch (cause) {
      setError(
        cause instanceof Error
          ? cause.message
          : "No se pudo iniciar una conversación nueva.",
      );
    } finally {
      setBusy(false);
    }
  };

  const changeModel = async (nextModel: ModelOption) => {
    if (
      !sessionId ||
      busy ||
      (nextModel.provider === model?.provider && nextModel.model === model.model)
    ) {
      return;
    }

    setBusy(true);
    setError(null);
    try {
      await api.switchModel(sessionId, nextModel);
      setModel(nextModel);
    } catch (cause) {
      setError(
        cause instanceof Error ? cause.message : "No se pudo cambiar el modelo.",
      );
    } finally {
      setBusy(false);
    }
  };

  const openSession = async (id: string) => {
    setPaletteOpen(false);
    setPaletteQuery("");
    setBusy(true);
    setError(null);
    try {
      const session = await api.session(id);
      localStorage.setItem(sessionStorageKey, session.id);
      setSessionId(session.id);
      setMessages(session.messages);
      setModel(
        models.find(
          (item) =>
            item.provider === session.provider && item.model === session.model,
        ) ?? {
          provider: session.provider,
          model: session.model,
          label: `${session.provider} · ${session.model}`,
        },
      );
      setPage("chat");
    } catch (cause) {
      setError(
        cause instanceof Error
          ? cause.message
          : "No se pudo abrir la conversación.",
      );
    } finally {
      setBusy(false);
    }
  };

  const consulta = paletteQuery.trim().toLowerCase();
  const sesionesFiltradas = useMemo(
    () =>
      sessionSummaries.filter(
        (item) =>
          !consulta ||
          item.preview.toLowerCase().includes(consulta) ||
          item.model.toLowerCase().includes(consulta),
      ),
    [sessionSummaries, consulta],
  );
  const paginasFiltradas = useMemo(
    () =>
      navigation.filter(
        (item) => !consulta || item.label.toLowerCase().includes(consulta),
      ),
    [consulta],
  );
  const pageTitle =
    navigation.find((item) => item.id === page)?.label ?? "Ajustes";

  return (
    <div className="app-shell">
      <TopNav
        page={page}
        messages={messages}
        busy={busy}
        booting={booting}
        onNavigate={setPage}
        onNewConversation={startNewConversation}
        onOpenPalette={() => setPaletteOpen(true)}
        theme={theme}
        onToggleTheme={() =>
          setTheme((actual) => (actual === "light" ? "dark" : "light"))
        }
        onHelp={() =>
          setError(
            'Abre Chat y pregunta, por ejemplo: "¿cuándo tengo espacio esta semana?". La IA puede ayudarte a organizar tu agenda.',
          )
        }
      />

      <main className="main-area">
        <PageHeader title={pageTitle} model={model} />
        {(page === "today" || page === "week") && error && (
          <div className="agenda-error-wrap">
            <ErrorNotice message={error} onClose={() => setError(null)} />
          </div>
        )}
        {page === "chat" ? (
          <ChatPage
            model={model}
            messages={messages}
            draft={draft}
            busy={busy}
            booting={booting}
            error={error}
            sessionId={sessionId}
            onDraftChange={setDraft}
            onSend={sendMessage}
            onReset={resetConversation}
            onNavigate={setPage}
            onClearError={() => setError(null)}
          />
        ) : page === "settings" ? (
          <SettingsPage
            models={models}
            model={model}
            busy={busy}
            error={error}
            onChangeModel={changeModel}
            onClearError={() => setError(null)}
          />
        ) : page === "today" ? (
          <TodayPage agenda={agenda} onNavigate={setPage} />
        ) : page === "week" ? (
          <WeekPage agenda={agenda} onNavigate={setPage} />
        ) : page === "finance" ? (
          <FinancePage />
        ) : page === "habits" ? (
          <HabitTrackerPage />
        ) : page === "analytics" ? (
          <AnalyticsPage />
        ) : (
          <CapturePage onCreated={agenda.reload} />
        )}
      </main>

      {paletteOpen && (
        <div
          className="palette-overlay"
          role="presentation"
          onMouseDown={() => setPaletteOpen(false)}
        >
          <div
            className="command-palette"
            role="dialog"
            aria-modal="true"
            aria-label="Buscar en TAMAO"
            onMouseDown={(event) => event.stopPropagation()}
          >
            <div className="palette-search">
              <Search size={17} />
              <input
                ref={paletteInputRef}
                value={paletteQuery}
                onChange={(event) => setPaletteQuery(event.target.value)}
                placeholder="Buscar conversaciones o secciones..."
                aria-label="Buscar"
              />
              <button
                className="icon-button"
                onClick={() => setPaletteOpen(false)}
                aria-label="Cerrar búsqueda"
              >
                <X size={15} />
              </button>
            </div>
            <div className="palette-results">
              {paginasFiltradas.length > 0 && (
                <section>
                  <small>SECCIONES</small>
                  {paginasFiltradas.map(({ id, label, icon: Icon }) => (
                    <button
                      key={id}
                      onClick={() => {
                        setPage(id);
                        setPaletteOpen(false);
                      }}
                    >
                      <Icon size={15} />
                      <span>{label}</span>
                    </button>
                  ))}
                </section>
              )}
              <section>
                <small>CONVERSACIONES</small>
                {paletteLoading && (
                  <p className="palette-empty">
                    <LoaderCircle size={14} className="spin" /> Cargando...
                  </p>
                )}
                {!paletteLoading && sesionesFiltradas.length === 0 && (
                  <p className="palette-empty">Sin conversaciones guardadas.</p>
                )}
                {sesionesFiltradas.map((item) => (
                  <button
                    key={item.id}
                    onClick={() => void openSession(item.id)}
                    disabled={busy}
                  >
                    <MessageCircle size={15} />
                    <span>
                      <b>{item.preview}</b>
                      <em>
                        {item.provider} · {item.model}
                      </em>
                    </span>
                  </button>
                ))}
              </section>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

type TopNavProps = {
  page: Page;
  messages: ChatMessage[];
  busy: boolean;
  booting: boolean;
  onNavigate: (page: Page) => void;
  onNewConversation: () => void;
  onOpenPalette: () => void;
  theme: Theme;
  onToggleTheme: () => void;
  onHelp: () => void;
};

function TopNav({
  page,
  messages,
  busy,
  booting,
  onNavigate,
  onNewConversation,
  onOpenPalette,
  theme,
  onToggleTheme,
  onHelp,
}: TopNavProps) {
  const recentMessage = messages.find((message) => message.role === "user");

  return (
    <header className="topnav">
      <div className="topnav-inner">
        <button
          className="brand"
          onClick={() => onNavigate("week")}
          aria-label="Ir al inicio"
          title="Inicio"
        >
          <span className="brand-mark">
            <Sparkles size={16} />
          </span>
          <b>
            life<span>os</span>
          </b>
        </button>

        <nav className="topnav-links" aria-label="Navegación principal">
          {navigation.map(({ id, label, icon: Icon }) => (
            <button
              key={id}
              className={`nav-item ${page === id ? "active" : ""}`}
              onClick={() => onNavigate(id)}
              aria-current={page === id ? "page" : undefined}
              title={label}
            >
              <Icon size={15} />
              <span>{label}</span>
            </button>
          ))}
        </nav>

        <div className="topnav-actions">
          <button
            className="topnav-search"
            onClick={onOpenPalette}
            aria-label="Buscar"
            title="Buscar (⌘/Ctrl K)"
          >
            <Search size={15} />
            <span>Buscar</span>
            <kbd>⌘K</kbd>
          </button>
          {recentMessage && (
            <button
              className="recent"
              onClick={() => onNavigate("chat")}
              aria-label="Abrir conversación reciente"
              title={recentMessage.content}
            >
              <MessageCircle size={14} />
              <span>{recentMessage.content}</span>
            </button>
          )}
          <button
            className="theme-toggle"
            onClick={onToggleTheme}
            aria-label={
              theme === "light" ? "Activar modo oscuro" : "Activar modo claro"
            }
            title={theme === "light" ? "Modo oscuro" : "Modo claro"}
          >
            {theme === "light" ? <Moon size={16} /> : <Sun size={16} />}
          </button>
          <button
            className={`nav-item icon-only ${page === "settings" ? "active" : ""}`}
            onClick={() => onNavigate("settings")}
            aria-label="Ajustes"
            title="Ajustes"
          >
            <Settings2 size={16} />
          </button>
          <button
            className="nav-item icon-only"
            onClick={onHelp}
            aria-label="Ayuda"
            title="Ayuda"
          >
            <CircleHelp size={16} />
          </button>
          <button
            className="new-chat"
            onClick={() => void onNewConversation()}
            disabled={busy || booting}
            aria-label="Nueva conversación"
            title="Nueva conversación"
          >
            <Plus size={15} /> Nueva
          </button>
        </div>
      </div>
    </header>
  );
}

const categoriasInicio: {
  id: Page;
  label: string;
  icon: typeof MessageCircle;
  tint: string;
}[] = [
  { id: "week", label: "Inicio", icon: LayoutDashboard, tint: "tint-neutral" },
  { id: "today", label: "Hoy", icon: CalendarDays, tint: "tint-blue" },
  { id: "capture", label: "Capturar", icon: Inbox, tint: "tint-beige" },
  { id: "chat", label: "Chat", icon: MessageCircle, tint: "tint-lavender" },
  { id: "finance", label: "Finanzas", icon: Wallet, tint: "tint-butter" },
  { id: "habits", label: "Hábitos", icon: Flame, tint: "tint-rose" },
  { id: "analytics", label: "Analítica", icon: BarChart3, tint: "tint-neutral" },
];

function HomeShowcase({
  onNavigate,
  tasks,
  loading,
}: {
  onNavigate: (page: Page) => void;
  tasks: AgendaTask[];
  loading: boolean;
}) {
  const hoy = useMemo(() => new Date(), []);
  const dias = useMemo(
    () => Array.from({ length: 7 }, (_, index) => addDays(hoy, index)),
    [hoy],
  );
  const porDia = useMemo(() => {
    const grupos = new Map<string, AgendaTask[]>();
    dias.forEach((dia) => grupos.set(dateKey(dia), []));
    for (const task of tasks) {
      const fecha = parseAgendaDate(task.fecha_inicio);
      if (!fecha) continue;
      grupos.get(dateKey(fecha))?.push(task);
    }
    for (const lista of grupos.values()) {
      lista.sort(
        (a, b) =>
          (parseAgendaDate(a.fecha_inicio)?.getTime() ?? 0) -
          (parseAgendaDate(b.fecha_inicio)?.getTime() ?? 0),
      );
    }
    return grupos;
  }, [tasks, dias]);
  const diasConTareas = dias.filter(
    (dia) => (porDia.get(dateKey(dia))?.length ?? 0) > 0,
  );
  const totalProximas = dias.reduce(
    (total, dia) => total + (porDia.get(dateKey(dia))?.length ?? 0),
    0,
  );
  const swatches = ["", "blue", "butter", "green"];

  return (
    <>
      <section className="showcase-hero" aria-label="Bienvenida">
        <div className="showcase-copy">
          <span className="eyebrow">Tu espacio personal</span>
          <h1>Todo en su lugar.</h1>
          <p>
            Agenda, finanzas, hábitos y conversación en una sola interfaz
            serena, diseñada para pensar con claridad.
          </p>
          <div className="showcase-actions">
            <button
              className="primary-button"
              onClick={() => onNavigate("today")}
            >
              Ver mi día <ChevronRight size={15} />
            </button>
            <button
              className="ghost-button"
              onClick={() => onNavigate("chat")}
            >
              Abrir Chat
            </button>
          </div>
        </div>

        <div className="showcase-product">
          <div className="showcase-panel">
            <div className="showcase-panel-head">
              <small>Próximos días</small>
              <strong>
                {totalProximas
                  ? `${totalProximas} ${totalProximas === 1 ? "tarea" : "tareas"}`
                  : "Sin tareas"}
              </strong>
            </div>
            <div className="showcase-days" aria-label="Próximos siete días">
              {dias.map((dia, index) => {
                const key = dateKey(dia);
                const cantidad = porDia.get(key)?.length ?? 0;
                return (
                  <div
                    key={key}
                    className={`showcase-day${cantidad ? " has-tasks" : ""}${index === 0 ? " is-today" : ""}`}
                  >
                    <small>{index === 0 ? "Hoy" : capitalize(shortWeekday(key))}</small>
                    <strong>{dia.getDate()}</strong>
                    {cantidad > 0 && <i />}
                  </div>
                );
              })}
            </div>
            <div className="showcase-rows">
              {loading ? (
                <div className="showcase-empty">
                  <strong>Cargando agenda...</strong>
                </div>
              ) : diasConTareas.length ? (
                diasConTareas.slice(0, 3).map((dia) => {
                  const key = dateKey(dia);
                  const lista = porDia.get(key) ?? [];
                  return (
                    <div className="showcase-day-group" key={key}>
                      <div className="showcase-day-label">
                        {key === dateKey(hoy)
                          ? "Hoy"
                          : `${capitalize(shortWeekday(key))} ${dia.getDate()}`}
                      </div>
                      {lista.slice(0, 2).map((task, index) => (
                        <div className="showcase-task-row" key={taskKey(task)}>
                          <i className={`showcase-swatch ${swatches[index % swatches.length]}`} />
                          <div>
                            <strong>{task.nombre}</strong>
                            <small>
                              {task.estado ? capitalize(task.estado) : "Pendiente"}
                            </small>
                          </div>
                          <time>{taskSchedule(task)}</time>
                        </div>
                      ))}
                    </div>
                  );
                })
              ) : (
                <div className="showcase-empty">
                  <strong>No hay tareas próximas</strong>
                  <small>En los próximos siete días no hay actividades programadas.</small>
                </div>
              )}
            </div>
            <div className="showcase-mini-grid">
              <div className="showcase-mini-tile tint-lavender">
                <small>Enfoque</small>
                <strong>{totalProximas}</strong>
                <span>próximas actividades</span>
              </div>
              <div className="showcase-mini-tile tint-blue">
                <small>Conversación</small>
                <strong>IA</strong>
                <span>con contexto local</span>
              </div>
            </div>
          </div>
        </div>
      </section>

      <nav className="category-rail" aria-label="Categorías">
        {categoriasInicio.map(({ id, label, icon: Icon, tint }) => (
          <button
            key={id}
            className={`category-item ${tint}`}
            onClick={() => onNavigate(id)}
          >
            <span className="category-icon">
              <Icon size={16} />
            </span>
            {label}
          </button>
        ))}
      </nav>

      <section className="product-grid" aria-label="Áreas de trabajo">
        <article className="product-card tint-blue">
          <div className="product-visual">
            <div className="visual-frame">
              <div className="visual-head">
                <span>Esta semana</span>
                <b>Agenda</b>
              </div>
              <div className="visual-calendar">
                {Array.from({ length: 14 }, (_, index) => (
                  <i
                    key={index}
                    className={
                      index === 3
                        ? "today"
                        : index % 4 === 0 || index === 9
                          ? "marked"
                          : ""
                    }
                  />
                ))}
              </div>
              <div className="visual-dots">
                {Array.from({ length: 7 }, (_, index) => (
                  <i key={index} className={index < 5 ? "on" : ""} />
                ))}
              </div>
            </div>
          </div>
          <div className="product-copy">
            <small>Planificación</small>
            <h3>Agenda y enfoque</h3>
            <p>Organiza tus días, reprograma con arrastrar y suelta y mantén el panorama semanal a la vista.</p>
            <button className="product-link" onClick={() => onNavigate("today")}>
              Abrir mi día <ChevronRight size={15} />
            </button>
          </div>
        </article>

        <article className="product-card tint-butter">
          <div className="product-visual">
            <div className="visual-frame">
              <div className="visual-head">
                <span>Resumen</span>
                <b>Finanzas</b>
              </div>
              <div className="visual-bars">
                <i />
                <i />
                <i />
                <i />
                <i />
                <i />
              </div>
            </div>
          </div>
          <div className="product-copy">
            <small>Claridad</small>
            <h3>Finanzas claras</h3>
            <p>Registra movimientos, importa extractos y entiende tus categorías sin ruido visual.</p>
            <button className="product-link" onClick={() => onNavigate("finance")}>
              Ver finanzas <ChevronRight size={15} />
            </button>
          </div>
        </article>

        <article className="product-card tint-rose">
          <div className="product-visual">
            <div className="visual-frame">
              <div className="visual-head">
                <span>Constancia</span>
                <b>Hábitos</b>
              </div>
              <div className="visual-dots">
                {Array.from({ length: 14 }, (_, index) => (
                  <i key={index} className={index % 5 !== 4 ? "on" : ""} />
                ))}
              </div>
              <div className="visual-dots">
                {Array.from({ length: 7 }, (_, index) => (
                  <i key={index} className={index < 4 ? "on" : ""} />
                ))}
              </div>
            </div>
          </div>
          <div className="product-copy">
            <small>Ritmo</small>
            <h3>Hábitos constantes</h3>
            <p>Sigue tus rutinas con una vista sencilla y coeficiente de constancia.</p>
            <button className="product-link" onClick={() => onNavigate("habits")}>
              Ver hábitos <ChevronRight size={15} />
            </button>
          </div>
        </article>

        <article className="product-card tint-lavender">
          <div className="product-visual">
            <div className="visual-frame visual-chat">
              <div className="visual-head">
                <span>Asistente</span>
                <b>Conversación</b>
              </div>
              <div className="visual-bubble">
                <span />
                <span />
              </div>
              <div className="visual-bubble answer">
                <span />
                <span />
              </div>
            </div>
          </div>
          <div className="product-copy">
            <small>Contexto</small>
            <h3>Chat con contexto</h3>
            <p>Pregunta sobre tu agenda y tus datos en lenguaje natural, con tus sesiones siempre a mano.</p>
            <button className="product-link" onClick={() => onNavigate("chat")}>
              Iniciar conversación <ChevronRight size={15} />
            </button>
          </div>
        </article>
      </section>
    </>
  );
}

function PageHeader({
  title,
  model,
}: {
  title: string;
  model: ModelOption | null;
}) {
  const date = new Intl.DateTimeFormat("es-MX", {
    weekday: "long",
    day: "numeric",
    month: "short",
  }).format(new Date());

  return (
    <header className="topbar">
      <div className="topbar-copy">
        <span className="topbar-eyebrow">TAMAO / {title}</span>
        <strong className="topbar-greeting">{greeting()}</strong>
      </div>
      <div className="topbar-status">
        <span className="status-chip">
          <i className="status-dot green" /> Sesión local
        </span>
        <span className="status-chip">
          <i className="status-dot violet" /> {model?.label ?? "Modelo"}
        </span>
        <span className="topbar-date">{date}</span>
      </div>
    </header>
  );
}

type ChatPageProps = {
  model: ModelOption | null;
  messages: ChatMessage[];
  draft: string;
  busy: boolean;
  booting: boolean;
  error: string | null;
  sessionId: string | null;
  onDraftChange: (value: string) => void;
  onSend: () => void;
  onReset: () => void;
  onNavigate: (page: Page) => void;
  onClearError: () => void;
};

function ChatPage({
  model,
  messages,
  draft,
  busy,
  booting,
  error,
  sessionId,
  onDraftChange,
  onSend,
  onReset,
  onNavigate,
  onClearError,
}: ChatPageProps) {
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, busy]);

  const onComposerKey = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      onSend();
    }
  };

  return (
    <section className="chat-view">
      <div className="chat-toolbar">
        <div className="active-model">
          <span>
            <Sparkles size={13} />
          </span>
          {model?.label ?? "Asistente"}
          <i />
        </div>
        <button
          className="quiet-button"
          onClick={() => void onReset()}
          disabled={!messages.length || busy}
        >
          <Trash2 size={14} /> Limpiar
        </button>
      </div>

      <div
        className={`conversation ${messages.length ? "" : "conversation-empty"}`}
      >
        {booting ? (
          <LoadingMessage />
        ) : messages.length ? (
          <MessageList
            messages={messages}
            busy={busy}
            bottomRef={bottomRef}
          />
        ) : (
          <Welcome onSuggestion={(value) => {
            onDraftChange(value);
            inputRef.current?.focus();
          }} />
        )}
      </div>

      <div className="composer-wrap">
        {error && <ErrorNotice message={error} onClose={onClearError} />}
        <div className="composer">
          <textarea
            ref={inputRef}
            value={draft}
            onChange={(event) => onDraftChange(event.target.value)}
            onKeyDown={onComposerKey}
            placeholder="Escribe un mensaje…"
            rows={1}
            disabled={booting || !sessionId}
          />
          <div className="composer-footer">
            <button onClick={() => onNavigate("settings")}>
              <Sparkles size={13} />
              {model?.label ?? "Modelo"}
              <ChevronDown size={13} />
            </button>
            <small>
              Enter para enviar <span>·</span> Shift + Enter para nueva línea
            </small>
            <button
              className="send"
              onClick={() => void onSend()}
              disabled={!draft.trim() || busy || !sessionId}
              aria-label="Enviar"
            >
              {busy ? (
                <LoaderCircle className="spin" size={17} />
              ) : (
                <ArrowUp size={18} />
              )}
            </button>
          </div>
        </div>
        <div className="privacy">
          TAMAO puede cometer errores. Verifica la información importante.
        </div>
      </div>
    </section>
  );
}

function MessageList({
  messages,
  busy,
  bottomRef,
}: {
  messages: ChatMessage[];
  busy: boolean;
  bottomRef: RefObject<HTMLDivElement>;
}) {
  return (
    <div className="messages">
      {messages.map((message, index) => (
        <article
          key={`${index}-${message.role}`}
          className={`message ${message.role}`}
        >
          {message.role === "assistant" && (
            <div className="assistant-avatar">
              <Sparkles size={14} />
            </div>
          )}
          <div className="message-body">
            {message.role === "assistant" && (
              <small>
                TAMAO <span>·</span> Asistente
              </small>
            )}
            <p>{message.content}</p>
          </div>
          {message.role === "user" && <div className="user-avatar">A</div>}
        </article>
      ))}
      {busy && <ThinkingIndicator />}
      <div ref={bottomRef} />
    </div>
  );
}

function ThinkingIndicator() {
  return (
    <div className="thinking">
      <i />
      <i />
      <i />
      <span>TAMAO está pensando</span>
    </div>
  );
}

function LoadingMessage() {
  return (
    <div className="loading">
      <LoaderCircle className="spin" size={20} />
      Preparando tu espacio…
    </div>
  );
}

function Welcome({ onSuggestion }: { onSuggestion: (value: string) => void }) {
  const suggestions = [
    "¿Qué pendientes tengo esta semana?",
    "¿Cuándo tengo espacio para estudiar?",
    "Ayúdame a organizar mi día",
    "Quiero agregar algo a mi agenda",
  ];

  return (
    <div className="welcome">
      <div className="welcome-icon">
        <Sparkles size={22} />
      </div>
      <small>TU ASISTENTE PERSONAL</small>
      <h1>¿Qué tienes en mente?</h1>
      <p>
        Organiza tu agenda, captura una idea o piensa en voz alta.
        <br />
        Estoy aquí para ayudarte a poner orden.
      </p>
      <div className="suggestions">
        {suggestions.map((suggestion) => (
          <button
            key={suggestion}
            onClick={() => onSuggestion(suggestion)}
          >
            {suggestion}
            <ArrowUp size={13} />
          </button>
        ))}
      </div>
    </div>
  );
}

type SettingsPageProps = {
  models: ModelOption[];
  model: ModelOption | null;
  busy: boolean;
  error: string | null;
  onChangeModel: (model: ModelOption) => void;
  onClearError: () => void;
};

function SettingsPage({
  models,
  model,
  busy,
  error,
  onChangeModel,
  onClearError,
}: SettingsPageProps) {
  const selectModel = (event: ChangeEvent<HTMLSelectElement>) => {
    const selected = models.find(
      (item) => `${item.provider}:${item.model}` === event.target.value,
    );
    if (selected) void onChangeModel(selected);
  };

  return (
    <section className="settings">
      <div className="eyebrow">PERSONALIZA TU ESPACIO</div>
      <h1>Ajustes</h1>
      <p className="settings-lede">
        Configura cómo quieres que funcione tu asistente.
      </p>
      {error && <ErrorNotice message={error} onClose={onClearError} />}

      <div className="settings-card">
        <div className="setting-icon purple">
          <Sparkles size={17} />
        </div>
        <div className="setting-copy">
          <h2>Modelo de inteligencia</h2>
          <p>
            Elige el modelo para esta conversación. Tu historial se conserva al
            cambiarlo.
          </p>
        </div>
        <label className="select-wrap">
          <span className="sr-only">Modelo</span>
          <select
            value={model ? `${model.provider}:${model.model}` : ""}
            onChange={selectModel}
            disabled={busy || !models.length}
          >
            {models.map((item) => (
              <option
                key={`${item.provider}:${item.model}`}
                value={`${item.provider}:${item.model}`}
              >
                {item.label} · {item.model}
              </option>
            ))}
          </select>
          <ChevronDown size={14} />
        </label>
      </div>

      <div className="settings-card">
        <div className="setting-icon green">
          <Check size={17} />
        </div>
        <div className="setting-copy">
          <h2>Privacidad de sesión</h2>
          <p>
            La conversación vive temporalmente en memoria y se elimina al
            reiniciar el servidor.
          </p>
        </div>
        <span className="pill">Activa</span>
      </div>

      <div className="side-label settings-label">TU ESPACIO</div>
      <div className="settings-card compact">
        <div className="setting-copy">
          <h2>Agenda conectada</h2>
          <p>Las tareas y eventos se gestionan en tu espacio de Notion.</p>
        </div>
        <span className="notion-pill">
          <i /> Notion
        </span>
      </div>
    </section>
  );
}

function ErrorNotice({
  message,
  onClose,
}: {
  message: string;
  onClose: () => void;
}) {
  return (
    <div className="error" role="alert">
      <span>{message}</span>
      <button onClick={onClose}>Cerrar</button>
    </div>
  );
}

type AgendaAction = { kind: "complete" } | { kind: "move"; fecha: string };

type AgendaController = {
  tasks: AgendaTask[];
  loading: boolean;
  error: string | null;
  reload: () => Promise<void>;
  completeTask: (task: AgendaTask) => void;
  moveTask: (task: AgendaTask, fecha: string) => void;
  retry: (task: AgendaTask) => void;
  pending: Record<string, boolean>;
  failed: Record<string, string | null>;
};

function useAgendaData(): AgendaController {
  const [tasks, setTasks] = useState<AgendaTask[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState<Record<string, boolean>>({});
  const [failed, setFailed] = useState<Record<string, string | null>>({});
  const inFlight = useRef<Record<string, boolean>>({});
  const actions = useRef<Record<string, AgendaAction>>({});

  const reload = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setTasks(await api.all());
    } catch (cause) {
      setError(
        cause instanceof Error ? cause.message : "No se pudo cargar la agenda.",
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void reload();
  }, [reload]);

  const run = useCallback(async (task: AgendaTask, action: AgendaAction) => {
    const key = taskKey(task);
    if (inFlight.current[key]) return;
    inFlight.current[key] = true;
    actions.current[key] = action;
    setPending((current) => ({ ...current, [key]: true }));
    setFailed((current) => ({ ...current, [key]: null }));

    if (action.kind === "complete") {
      setTasks((current) =>
        current.map((item) =>
          taskKey(item) === key ? { ...item, estado: "Completado" } : item,
        ),
      );
    } else {
      const sufijoInicio = task.fecha_inicio?.includes("T")
        ? task.fecha_inicio.slice(task.fecha_inicio.indexOf("T"))
        : "";
      const sufijoFin = task.fecha_fin?.includes("T")
        ? task.fecha_fin.slice(task.fecha_fin.indexOf("T"))
        : "";
      setTasks((current) =>
        current.map((item) =>
          taskKey(item) === key
            ? {
                ...item,
                fecha_inicio: `${action.fecha}${sufijoInicio}`,
                fecha_fin: item.fecha_fin ? `${action.fecha}${sufijoFin}` : null,
              }
            : item,
        ),
      );
    }

    try {
      const response =
        action.kind === "complete"
          ? await api.completeTask(task.id)
          : await api.moveTask(task.id, action.fecha);
      setTasks((current) =>
        current.map((item) => (taskKey(item) === key ? response.task : item)),
      );
    } catch (cause) {
      const message =
        cause instanceof Error ? cause.message : "No se pudo guardar el cambio.";
      setFailed((current) => ({ ...current, [key]: message }));
      setTasks((current) =>
        current.map((item) => (taskKey(item) === key ? task : item)),
      );
    } finally {
      inFlight.current[key] = false;
      setPending((current) => ({ ...current, [key]: false }));
    }
  }, []);

  const completeTask = useCallback(
    (task: AgendaTask) => void run(task, { kind: "complete" }),
    [run],
  );

  const moveTask = useCallback(
    (task: AgendaTask, fecha: string) => void run(task, { kind: "move", fecha }),
    [run],
  );

  const retry = useCallback(
    (task: AgendaTask) => {
      const action = actions.current[taskKey(task)];
      if (action) void run(task, action);
    },
    [run],
  );

  return {
    tasks,
    loading,
    error,
    reload,
    completeTask,
    moveTask,
    retry,
    pending,
    failed,
  };
}

function Stat({
  value,
  label,
  tone,
  suffix = "",
}: {
  value: number | string;
  label: string;
  tone?: string;
  suffix?: string;
}) {
  return (
    <div className={`stat${tone ? ` ${tone}` : ""}`}>
      <strong>
        {value}
        {suffix}
      </strong>
      <span>{label}</span>
    </div>
  );
}

function Notes({ notas }: { notas: string[] }) {
  if (!notas.length) return null;
  return (
    <div className="summary-notes">
      {notas.map((nota, index) => (
        <p key={index}>{nota}</p>
      ))}
    </div>
  );
}

function AgendaStatus({
  loading,
  error,
  onRetry,
}: {
  loading: boolean;
  error: string | null;
  onRetry: () => void;
}) {
  if (loading) {
    return (
      <div className="agenda-state">
        <LoaderCircle size={18} className="spin" /> Cargando agenda...
      </div>
    );
  }

  if (error) {
    return (
      <div className="agenda-state error" role="alert">
        <span>{error}</span>
        <button onClick={onRetry}>
          <RefreshCw size={14} /> Reintentar
        </button>
      </div>
    );
  }

  return null;
}

function TaskCard({
  task,
  pending = false,
  failure = null,
  onComplete,
  onRetry,
}: {
  task: AgendaTask;
  pending?: boolean;
  failure?: string | null;
  onComplete: (task: AgendaTask) => void;
  onRetry: (task: AgendaTask) => void;
}) {
  const done = isCompleted(task) || pending;
  return (
    <article
      className={`task-card${done ? " is-complete" : ""}${pending ? " is-pending" : ""}${failure ? " is-failed" : ""}`}
    >
      <div className="task-card-top">
        <label className="task-check">
          <input
            type="checkbox"
            aria-label={`Marcar "${task.nombre}" como completada`}
            checked={done}
            disabled={pending || (isCompleted(task) && !failure)}
            onChange={() => {
              if (!done) onComplete(task);
            }}
          />
          <span className="task-check-box" aria-hidden="true">
            {pending ? (
              <LoaderCircle size={12} className="spin" />
            ) : (
              <Check size={12} />
            )}
          </span>
        </label>
        <span className={`status-pill ${failure ? "failed" : statusClass(task.estado)}`}>
          {failure ? "Error" : task.estado ? capitalize(task.estado) : "Sin estado"}
        </span>
        {task.tipo && <span className="task-type">{task.tipo}</span>}
      </div>
      <h3>{task.nombre}</h3>
      <div className="task-meta">
        {task.fecha_inicio && (
          <span>
            <CalendarDays size={14} /> {taskDay(task.fecha_inicio)}
          </span>
        )}
        <span>
          <Clock3 size={14} /> {taskSchedule(task)}
        </span>
        {task.area && <span>{task.area}</span>}
      </div>
      {task.descripcion && <p className="task-description">{task.descripcion}</p>}
      {failure && (
        <div className="task-failure" role="alert">
          <span>{failure}</span>
          <button onClick={() => onRetry(task)}>
            <RefreshCw size={12} /> Reintentar
          </button>
        </div>
      )}
    </article>
  );
}

function TaskList({
  tasks,
  emptyMessage,
  pending,
  failed,
  onComplete,
  onRetry,
}: {
  tasks: AgendaTask[];
  emptyMessage: string;
  pending: Record<string, boolean>;
  failed: Record<string, string | null>;
  onComplete: (task: AgendaTask) => void;
  onRetry: (task: AgendaTask) => void;
}) {
  if (!tasks.length) {
    return (
      <div className="empty-state">
        <Inbox size={26} />
        <h2>Todo despejado</h2>
        <p>{emptyMessage}</p>
      </div>
    );
  }

  return (
    <div className="task-grid">
      {tasks.map((task) => (
        <TaskCard
          key={taskKey(task)}
          task={task}
          pending={!!pending[taskKey(task)]}
          failure={failed[taskKey(task)] ?? null}
          onComplete={onComplete}
          onRetry={onRetry}
        />
      ))}
    </div>
  );
}

function TodayPage({
  agenda,
  onNavigate,
}: {
  agenda: AgendaController;
  onNavigate: (page: Page) => void;
}) {
  const { tasks, loading, error, reload, pending, failed, completeTask, retry } =
    agenda;
  const hoy = useMemo(() => new Date(), []);
  const claveHoy = dateKey(hoy);
  const deHoy = useMemo(
    () =>
      tasks.filter((task) => {
        const inicio = parseAgendaDate(task.fecha_inicio);
        if (!inicio) return false;
        if (sameDay(task.fecha_inicio, claveHoy)) return true;
        if (!task.fecha_fin) return false;
        const fin = parseAgendaDate(task.fecha_fin);
        return !!fin && dateKey(inicio) <= claveHoy && claveHoy <= dateKey(fin);
      }),
    [tasks, claveHoy],
  );

  return (
    <section className="agenda-page">
      <header className="agenda-hero">
        <div>
          <small>
            {hoy.toLocaleDateString("es-MX", {
              weekday: "long",
              day: "numeric",
              month: "long",
            })}
          </small>
          <h1>Hoy</h1>
          <p>Una vista rápida de lo que tienes pendiente.</p>
        </div>
        <div className="agenda-hero-actions">
          <button className="ghost-button" onClick={() => void reload()}>
            <RefreshCw size={15} /> Actualizar
          </button>
          <button
            className="primary-button"
            onClick={() => onNavigate("capture")}
          >
            <Plus size={15} /> Nueva tarea
          </button>
        </div>
      </header>

      <AgendaStatus
        loading={loading}
        error={error}
        onRetry={() => void reload()}
      />
      <TaskList
        tasks={deHoy}
        emptyMessage="No tienes tareas programadas para hoy."
        pending={pending}
        failed={failed}
        onComplete={completeTask}
        onRetry={retry}
      />
    </section>
  );
}

function WeeklySummary({ tasks, onRefresh }: { tasks: AgendaTask[]; onRefresh: () => void }) {
  const [data, setData] = useState<AgendaSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError(null);
    api
      .summary()
      .then((result) => {
        if (active) setData(result);
      })
      .catch((cause) => {
        if (active) {
          setError(
            cause instanceof Error ? cause.message : "No se pudo cargar el resumen.",
          );
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [tasks, attempt]);

  const diario = data?.por_dia ?? [];
  const maximo = Math.max(1, ...diario.map((dia) => Math.max(dia.programadas, dia.completadas)));
  const radio = 26;
  const circunferencia = 2 * Math.PI * radio;
  const progreso = Math.min(100, Math.max(0, data?.porcentaje ?? 0));

  return (
    <section className="summary-panel">
      <header className="section-heading">
        <div>
          <small>RESUMEN SEMANAL</small>
          <h2>
            <Target size={15} /> Tu semana en números
          </h2>
        </div>
        <button className="ghost-button" onClick={onRefresh}>
          <RefreshCw size={14} /> Actualizar
        </button>
      </header>
      {loading ? (
        <div className="agenda-state">
          <LoaderCircle size={16} className="spin" /> Calculando resumen...
        </div>
      ) : error ? (
        <div className="agenda-state error" role="alert">
          <span>{error}</span>
          <button onClick={() => setAttempt((value) => value + 1)}>
            <RefreshCw size={14} /> Reintentar
          </button>
        </div>
      ) : data ? (
        <>
          <div className="summary-body">
            <div className="summary-ring">
              <svg viewBox="0 0 64 64" aria-hidden="true">
                <circle className="ring-track" cx="32" cy="32" r={radio} />
                <circle
                  className="ring-value"
                  cx="32"
                  cy="32"
                  r={radio}
                  strokeDasharray={circunferencia}
                  strokeDashoffset={circunferencia * (1 - progreso / 100)}
                />
              </svg>
              <strong>{progreso}%</strong>
              <small>completadas</small>
            </div>
            <div className="summary-stats">
              <Stat value={data.programadas} label="Programadas" />
              <Stat value={data.completadas} label="Completadas" tone="green" />
              <Stat value={data.pendientes} label="Pendientes" tone="violet" />
              <Stat value={data.vencidas} label="Vencidas" tone="amber" />
            </div>
            <div className="summary-bars" aria-label="Tareas por día">
              {diario.map((dia) => (
                <div
                  className="summary-bar"
                  key={dia.fecha}
                  title={`${shortDate(dia.fecha)} · ${dia.completadas} de ${dia.programadas} completadas`}
                >
                  <div className="bar-stack">
                    <span
                      className="bar-completadas"
                      style={{ height: `${(dia.completadas / maximo) * 100}%` }}
                    />
                    <span
                      className="bar-programadas"
                      style={{
                        height: `${(Math.max(0, dia.programadas - dia.completadas) / maximo) * 100}%`,
                      }}
                    />
                  </div>
                  <small>{shortWeekday(dia.fecha)}</small>
                  <b>{dia.fecha.slice(8, 10)}</b>
                </div>
              ))}
            </div>
          </div>
          <div className="summary-period">
            {shortDate(data.inicio)} — {shortDate(data.fin)}
          </div>
          {!data.historial_suficiente && <Notes notas={data.notas} />}
        </>
      ) : null}
    </section>
  );
}

function FinanceMiniDashboard() {
  const [data, setData] = useState<FinanceAnalytics | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    let active = true;
    setLoading(true);
    setError(null);
    api.analyticsFinance(30).then((result) => { if (active) setData(result); })
      .catch((cause) => { if (active) setError(cause instanceof Error ? cause.message : "No se pudieron cargar las finanzas."); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [attempt]);
  return (
    <section className="finance-mini-panel">
      <header className="section-heading">
        <div><small>FINANZAS · ÚLTIMOS 30 DÍAS</small><h2><Wallet size={15} /> Resumen financiero</h2></div>
        <button className="ghost-button" onClick={() => setAttempt((value) => value + 1)} disabled={loading}><RefreshCw size={14} /> Actualizar</button>
      </header>
      {loading ? <div className="agenda-state"><LoaderCircle size={16} className="spin" /> Cargando finanzas...</div>
        : error ? <div className="agenda-state error" role="alert"><span>{error}</span><button onClick={() => setAttempt((value) => value + 1)}>Reintentar</button></div>
          : data ? <div className="finance-mini-stats">
            <Stat value={money(data.ingresos)} label="Ingresos" tone="green" />
            <Stat value={money(data.gastos)} label="Gastos" tone="amber" />
            <Stat value={money(data.neto)} label="Balance neto" tone={data.neto >= 0 ? "violet" : "amber"} />
            <Stat value={`${data.tasa_ahorro}%`} label="Tasa de ahorro" />
          </div> : null}
    </section>
  );
}

function WeekPage({
  agenda,
  onNavigate,
}: {
  agenda: AgendaController;
  onNavigate: (page: Page) => void;
}) {
  const {
    tasks,
    loading,
    error,
    reload,
    moveTask,
    retry,
    pending,
    failed,
  } = agenda;
  const [dragOver, setDragOver] = useState<string | null>(null);
  const dragging = useRef<string | null>(null);
  const hoy = useMemo(() => new Date(), []);
  const dias = useMemo(
    () => Array.from({ length: 7 }, (_, index) => addDays(hoy, index)),
    [hoy],
  );
  const agrupadas = useMemo(() => {
    const grupos = new Map<string, AgendaTask[]>();
    dias.forEach((dia) => grupos.set(dateKey(dia), []));
    for (const task of tasks) {
      const fecha = parseAgendaDate(task.fecha_inicio);
      if (!fecha) continue;
      grupos.get(dateKey(fecha))?.push(task);
    }
    return grupos;
  }, [tasks, dias]);

  const onDragStart = (event: DragEvent<HTMLDivElement>, task: AgendaTask) => {
    const key = taskKey(task);
    dragging.current = key;
    event.dataTransfer.effectAllowed = "move";
    event.dataTransfer.setData("text/plain", key);
  };

  const onDrop = (event: DragEvent<HTMLDivElement>, fecha: string) => {
    event.preventDefault();
    setDragOver(null);
    const key = event.dataTransfer.getData("text/plain") || dragging.current;
    dragging.current = null;
    const task = tasks.find((item) => taskKey(item) === key);
    if (!task || sameDay(task.fecha_inicio, fecha)) return;
    moveTask(task, fecha);
  };

  return (
    <section className="agenda-page">
      <HomeShowcase onNavigate={onNavigate} tasks={tasks} loading={loading} />
      <FinanceMiniDashboard />
      <header className="agenda-hero">
        <div>
          <small>Próximos 7 días</small>
          <h1>Semana</h1>
          <p>Arrastra una tarea a otro día para reprogramarla.</p>
        </div>
        <div className="agenda-hero-actions">
          <button className="ghost-button" onClick={() => void reload()}>
            <RefreshCw size={15} /> Actualizar
          </button>
        </div>
      </header>

      <AgendaStatus
        loading={loading}
        error={error}
        onRetry={() => void reload()}
      />
      <WeeklySummary tasks={tasks} onRefresh={() => void reload()} />
      <div className="week-grid">
        {dias.map((dia) => {
          const key = dateKey(dia);
          const dayTasks = [...(agrupadas.get(key) ?? [])].sort((a, b) => {
            const inicioA = parseAgendaDate(a.fecha_inicio)?.getTime() ?? 0;
            const inicioB = parseAgendaDate(b.fecha_inicio)?.getTime() ?? 0;
            return inicioA - inicioB;
          });

          return (
            <div
              className={`day-column${key === dateKey(hoy) ? " today" : ""}${dragOver === key ? " drag-over" : ""}`}
              key={key}
              onDragOver={(event) => {
                event.preventDefault();
                event.dataTransfer.dropEffect = "move";
                if (dragOver !== key) setDragOver(key);
              }}
              onDragLeave={(event) => {
                if (!event.currentTarget.contains(event.relatedTarget as Node | null)) {
                  setDragOver(null);
                }
              }}
              onDrop={(event) => onDrop(event, key)}
            >
              <div className="day-heading">
                <small>{capitalize(shortWeekday(key))}</small>
                <strong>{dia.getDate()}</strong>
              </div>
              <div className="day-tasks">
                {dayTasks.length ? (
                  dayTasks.map((task) => {
                    const taskId = taskKey(task);
                    const taskPending = !!pending[taskId];
                    const taskFailure = failed[taskId];
                    return (
                      <div
                        className={`mini-task${taskPending ? " is-pending" : ""}${taskFailure ? " is-failed" : ""}`}
                        key={taskId}
                        draggable={!taskPending}
                        onDragStart={(event) => onDragStart(event, task)}
                        onDragEnd={() => {
                          dragging.current = null;
                          setDragOver(null);
                        }}
                        title="Arrastra a otro día para reprogramar"
                      >
                        <span className={`mini-dot ${statusClass(task.estado)}`} />
                        <div>
                          <strong>{task.nombre}</strong>
                          <small>{taskSchedule(task)}</small>
                          {taskPending && (
                            <small className="mini-saving">
                              <LoaderCircle size={11} className="spin" /> Guardando...
                            </small>
                          )}
                          {taskFailure && (
                            <div className="mini-failure" role="alert">
                              <span>{taskFailure}</span>
                              <button onClick={() => retry(task)}>
                                <RefreshCw size={11} /> Reintentar
                              </button>
                            </div>
                          )}
                        </div>
                      </div>
                    );
                  })
                ) : (
                  <span className="day-empty">Sin tareas</span>
                )}
              </div>
            </div>
          );
        })}
      </div>
    </section>
  );
}

type CaptureForm = {
  nombre: string;
  fecha: string;
  horaInicio: string;
  horaFin: string;
  tipo: string;
  area: string;
  estado: string;
  descripcion: string;
};

function initialCaptureForm(): CaptureForm {
  return {
    nombre: "",
    fecha: dateKey(new Date()),
    horaInicio: "",
    horaFin: "",
    tipo: "Tarea",
    area: "Personal",
    estado: "Pendiente",
    descripcion: "",
  };
}

function CapturePage({ onCreated }: { onCreated: () => void | Promise<void> }) {
  const [form, setForm] = useState<CaptureForm>(initialCaptureForm);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const update =
    (field: keyof CaptureForm) =>
    (
      event: ChangeEvent<
        HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement
      >,
    ) => {
      setForm((current) => ({ ...current, [field]: event.target.value }));
      setSuccess(null);
    };

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const nombre = form.nombre.trim();

    if (!nombre) {
      setError("Escribe un nombre para la tarea.");
      return;
    }
    if (form.horaInicio && form.horaFin && form.horaFin <= form.horaInicio) {
      setError("La hora de fin debe ser posterior a la hora de inicio.");
      return;
    }

    setSaving(true);
    setError(null);
    setSuccess(null);

    try {
      const fechaInicio = form.horaInicio
        ? `${form.fecha}T${form.horaInicio}`
        : form.fecha;
      const fechaFin = form.horaFin ? `${form.fecha}T${form.horaFin}` : "";
      const response = await api.createTask({
        nombre,
        fecha_inicio: fechaInicio,
        fecha_fin: fechaFin,
        estado: form.estado,
        tipo: form.tipo,
        area: form.area,
        descripcion: form.descripcion.trim(),
      });
      setSuccess(response.message);
      await onCreated();
      setForm((current) => ({
        ...current,
        nombre: "",
        descripcion: "",
        horaInicio: "",
        horaFin: "",
      }));
    } catch (cause) {
      setError(
        cause instanceof Error ? cause.message : "No se pudo guardar la tarea.",
      );
    } finally {
      setSaving(false);
    }
  };

  return (
    <section className="capture-page">
      <header className="agenda-hero">
        <div>
          <small>Captura rápida</small>
          <h1>Nueva tarea</h1>
          <p>Guárdala directamente en tu agenda de Notion.</p>
        </div>
      </header>

      {error && <ErrorNotice message={error} onClose={() => setError(null)} />}
      {success && <div className="success-notice">{success}</div>}

      <form className="capture-form" onSubmit={submit}>
        <label className="field full">
          <span>Nombre</span>
          <input
            value={form.nombre}
            onChange={update("nombre")}
            placeholder="¿Qué necesitas hacer?"
            required
          />
        </label>

        <label className="field">
          <span>Fecha</span>
          <input
            type="date"
            value={form.fecha}
            onChange={update("fecha")}
            required
          />
        </label>

        <label className="field">
          <span>Tipo</span>
          <select value={form.tipo} onChange={update("tipo")}>
            {TIPOS_TAREA.map((tipo) => (
              <option key={tipo} value={tipo}>
                {tipo}
              </option>
            ))}
          </select>
        </label>

        <label className="field">
          <span>Hora de inicio</span>
          <input
            type="time"
            value={form.horaInicio}
            onChange={update("horaInicio")}
          />
        </label>

        <label className="field">
          <span>Hora de fin</span>
          <input
            type="time"
            value={form.horaFin}
            onChange={update("horaFin")}
          />
        </label>

        <label className="field">
          <span>Área</span>
          <select value={form.area} onChange={update("area")}>
            {AREAS_TAREA.map((area) => (
              <option key={area} value={area}>
                {area}
              </option>
            ))}
          </select>
        </label>

        <label className="field">
          <span>Estado</span>
          <select value={form.estado} onChange={update("estado")}>
            {ESTADOS_TAREA.map((estado) => (
              <option key={estado} value={estado}>
                {estado}
              </option>
            ))}
          </select>
        </label>

        <label className="field full">
          <span>Descripción</span>
          <textarea
            value={form.descripcion}
            onChange={update("descripcion")}
            placeholder="Detalles opcionales"
            rows={4}
          />
        </label>

        <div className="capture-actions">
          <button type="submit" className="primary-button" disabled={saving}>
            {saving ? (
              <LoaderCircle size={15} className="spin" />
            ) : (
              <Plus size={15} />
            )}
            {saving ? "Guardando..." : "Guardar tarea"}
          </button>
        </div>
      </form>
    </section>
  );
}

const HABIT_FREQUENCIAS = ["Diaria", "Lunes a viernes", "Semanal", "Mensual"];

type HabitForm = {
  nombre: string;
  descripcion: string;
  frecuencia: string;
};

function HabitTrackerPage() {
  const [habits, setHabits] = useState<Habit[]>([]);
  const [levels, setLevels] = useState<Record<string, Record<string, number>>>({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [query, setQuery] = useState("");
  const [selectedDate, setSelectedDate] = useState(() => dateKey(new Date()));
  const [busy, setBusy] = useState<Record<string, boolean>>({});
  const [actionErrors, setActionErrors] = useState<Record<string, string | null>>({});
  const [form, setForm] = useState<HabitForm>({
    nombre: "",
    descripcion: "",
    frecuencia: "Diaria",
  });
  const [creating, setCreating] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [formSuccess, setFormSuccess] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [list, analytics] = await Promise.all([
        api.habits(),
        api.analyticsHabits(30).catch(() => null),
      ]);
      setHabits(list);
      if (analytics) {
        const mapa: Record<string, Record<string, number>> = {};
        for (const habit of analytics.habitos) {
          mapa[habit.id] = {};
          for (const cell of habit.heatmap) {
            mapa[habit.id][cell.fecha] = cell.nivel > 0 ? 1 : 0;
          }
        }
        setLevels(mapa);
      }
    } catch (cause) {
      setError(
        cause instanceof Error ? cause.message : "No se pudieron cargar los hábitos.",
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load, attempt]);

  const filtrados = useMemo(() => {
    const termino = query.trim().toLocaleLowerCase();
    if (!termino) return habits;
    return habits.filter((habit) =>
      `${habit.nombre} ${habit.descripcion} ${habit.frecuencia}`
        .toLocaleLowerCase()
        .includes(termino),
    );
  }, [habits, query]);

  const cambiarDia = (delta: number) => {
    setSelectedDate((current) =>
      dateKey(addDays(new Date(`${current}T00:00:00`), delta)),
    );
  };

  const toggle = async (habit: Habit) => {
    if (busy[habit.id]) return;
    const completado = (levels[habit.id]?.[selectedDate] ?? 0) === 0;
    setBusy((current) => ({ ...current, [habit.id]: true }));
    setActionErrors((current) => ({ ...current, [habit.id]: null }));
    setLevels((current) => ({
      ...current,
      [habit.id]: { ...current[habit.id], [selectedDate]: completado ? 1 : 0 },
    }));
    try {
      await api.setHabitCompletion(habit.id, {
        fecha: selectedDate,
        completado,
      });
      void load();
    } catch (cause) {
      setLevels((current) => ({
        ...current,
        [habit.id]: {
          ...current[habit.id],
          [selectedDate]: completado ? 0 : 1,
        },
      }));
      setActionErrors((current) => ({
        ...current,
        [habit.id]:
          cause instanceof Error ? cause.message : "No se pudo guardar el cumplimiento.",
      }));
    } finally {
      setBusy((current) => ({ ...current, [habit.id]: false }));
    }
  };

  const remove = async (habit: Habit) => {
    if (busy[habit.id]) return;
    setBusy((current) => ({ ...current, [habit.id]: true }));
    setActionErrors((current) => ({ ...current, [habit.id]: null }));
    try {
      await api.deleteHabit(habit.id);
      void load();
    } catch (cause) {
      setActionErrors((current) => ({
        ...current,
        [habit.id]:
          cause instanceof Error ? cause.message : "No se pudo eliminar el hábito.",
      }));
    } finally {
      setBusy((current) => ({ ...current, [habit.id]: false }));
    }
  };

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const nombre = form.nombre.trim();
    if (!nombre) {
      setFormError("Escribe un nombre para el hábito.");
      return;
    }
    setCreating(true);
    setFormError(null);
    setFormSuccess(null);
    try {
      const created = await api.createHabit({
        nombre,
        descripcion: form.descripcion.trim(),
        frecuencia: form.frecuencia,
      });
      setFormSuccess(`Hábito "${created.nombre}" creado correctamente.`);
      setForm({ nombre: "", descripcion: "", frecuencia: "Diaria" });
      void load();
    } catch (cause) {
      setFormError(
        cause instanceof Error ? cause.message : "No se pudo crear el hábito.",
      );
    } finally {
      setCreating(false);
    }
  };

  return (
    <section className="analytics-page">
      <header className="agenda-hero">
        <div>
          <small>RUTINAS Y CONSTANCIA</small>
          <h1>
            <Flame size={22} /> Hábitos
          </h1>
          <p>Registra tus cumplimientos y mantén tus rachas vivas.</p>
        </div>
        <div className="day-nav" aria-label="Día seleccionado">
          <button
            onClick={() => cambiarDia(-1)}
            aria-label="Día anterior"
            title="Día anterior"
          >
            <ChevronLeft size={15} />
          </button>
          <strong>{shortDate(selectedDate)}</strong>
          <button
            onClick={() => cambiarDia(1)}
            aria-label="Día siguiente"
            title="Día siguiente"
          >
            <ChevronRight size={15} />
          </button>
          <button
            className="day-nav-today"
            onClick={() => setSelectedDate(dateKey(new Date()))}
          >
            Hoy
          </button>
        </div>
      </header>

      <AgendaStatus
        loading={loading}
        error={error}
        onRetry={() => setAttempt((value) => value + 1)}
      />

      <div className="habit-toolbar">
        <label className="habit-search">
          <Search size={14} />
          <span className="sr-only">Buscar hábito</span>
          <input
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Buscar hábito..."
          />
        </label>
        <span className="habit-count">
          {filtrados.length} de {habits.length} hábitos
        </span>
      </div>

      {formError && <ErrorNotice message={formError} onClose={() => setFormError(null)} />}
      {formSuccess && <div className="success-notice">{formSuccess}</div>}

      <form className="habit-create" onSubmit={submit}>
        <label className="field">
          <span>Nuevo hábito</span>
          <input
            value={form.nombre}
            onChange={(event) => {
              setForm((current) => ({ ...current, nombre: event.target.value }));
              setFormSuccess(null);
            }}
            placeholder="Ej. Leer 20 minutos"
            required
          />
        </label>
        <label className="field">
          <span>Descripción</span>
          <input
            value={form.descripcion}
            onChange={(event) =>
              setForm((current) => ({ ...current, descripcion: event.target.value }))
            }
            placeholder="Opcional"
          />
        </label>
        <label className="field">
          <span>Frecuencia</span>
          <select
            value={form.frecuencia}
            onChange={(event) =>
              setForm((current) => ({ ...current, frecuencia: event.target.value }))
            }
          >
            {HABIT_FREQUENCIAS.map((frecuencia) => (
              <option key={frecuencia} value={frecuencia}>
                {frecuencia}
              </option>
            ))}
          </select>
        </label>
        <div className="habit-create-action">
          <button type="submit" className="primary-button" disabled={creating}>
            {creating ? (
              <LoaderCircle size={14} className="spin" />
            ) : (
              <Plus size={14} />
            )}
            {creating ? "Creando..." : "Crear hábito"}
          </button>
        </div>
      </form>

      {!loading && !error ? (
        filtrados.length ? (
          <div className="habit-grid">
            {filtrados.map((habit) => {
              const hecho = (levels[habit.id]?.[selectedDate] ?? 0) > 0;
              const fallo = actionErrors[habit.id];
              return (
                <article
                  className={`habit-card${hecho ? " done" : ""}`}
                  key={habit.id}
                >
                  <div className="habit-card-head">
                    <div className="habit-title">
                      <span className="habit-icon">
                        <Flame size={15} />
                      </span>
                      <div>
                        <h3>{habit.nombre}</h3>
                        <p>{habit.descripcion || habit.frecuencia}</p>
                      </div>
                    </div>
                    <button
                      className="icon-button danger"
                      onClick={() => void remove(habit)}
                      disabled={!!busy[habit.id]}
                      aria-label={`Eliminar ${habit.nombre}`}
                      title="Eliminar hábito"
                    >
                      <Trash2 size={14} />
                    </button>
                  </div>
                  <div className="habit-stats">
                    <Stat
                      value={habit.estadisticas.racha_actual}
                      label="Racha actual"
                      tone="amber"
                    />
                    <Stat
                      value={habit.estadisticas.racha_maxima}
                      label="Racha máxima"
                    />
                    <Stat
                      value={habit.estadisticas.porcentaje}
                      label="Cumplimiento"
                      tone="green"
                      suffix="%"
                    />
                  </div>
                  <button
                    className={`habit-check${hecho ? " done" : ""}`}
                    onClick={() => void toggle(habit)}
                    disabled={!!busy[habit.id]}
                    aria-label={`${hecho ? "Desmarcar" : "Marcar"} ${habit.nombre} para ${selectedDate}`}
                  >
                    {busy[habit.id] ? (
                      <LoaderCircle size={14} className="spin" />
                    ) : (
                      <Check size={14} />
                    )}
                    {busy[habit.id]
                      ? "Guardando..."
                      : hecho
                        ? "Cumplido"
                        : "Marcar cumplimiento"}
                  </button>
                  {fallo && (
                    <div className="habit-failure" role="alert">
                      <span>{fallo}</span>
                      <button onClick={() => void toggle(habit)}>
                        <RefreshCw size={12} /> Reintentar
                      </button>
                    </div>
                  )}
                </article>
              );
            })}
          </div>
        ) : (
          <div className="empty-state">
            <Inbox size={26} />
            <h2>{query ? "Sin coincidencias" : "Aún no hay hábitos"}</h2>
            <p>
              {query
                ? "Prueba con otro término de búsqueda."
                : "Crea tu primer hábito para empezar a registrar tu constancia."}
            </p>
          </div>
        )
      ) : null}
    </section>
  );
}

function ComparisonBar({
  label,
  value,
  max,
  tone,
}: {
  label: string;
  value: number;
  max: number;
  tone: string;
}) {
  return (
    <div className="compare-row">
      <span>{label}</span>
      <div className="compare-track">
        <i className={tone} style={{ width: `${max ? (value / max) * 100 : 0}%` }} />
      </div>
      <strong>{value}</strong>
    </div>
  );
}

function FinancePage() {
  const [dias, setDias] = useState<7 | 30 | 90>(30);
  const [data, setData] = useState<FinanceAnalytics | null>(null);
  const [dashboard, setDashboard] = useState<DashboardSummary | null>(null);
  const [movimientos, setMovimientos] = useState<FinanceTransaction[]>([]);
  const [edicion, setEdicion] = useState<{
    id: string;
    valores: UpdateFinanceInput;
  } | null>(null);
  const [form, setForm] = useState<CreateFinanceInput>({
    tipo: "gasto",
    monto: "",
    concepto: "",
    fecha: "",
    categoria: "",
  });
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [importOpen, setImportOpen] = useState(false);
  const [importText, setImportText] = useState("");
  const [importPreview, setImportPreview] = useState<FinanceImportPreview | null>(null);
  const [importing, setImporting] = useState(false);
  const importFileRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError(null);
    Promise.all([
      api.analyticsFinance(dias),
      api.financeTransactions({ limite: 40 }),
      api.dashboardSummary(dias),
    ])
      .then(([analytics, lista, panorama]) => {
        if (active) {
          setData(analytics);
          setMovimientos(lista);
          setDashboard(panorama);
        }
      })
      .catch((cause) => {
        if (active) {
          setError(
            cause instanceof Error
              ? cause.message
              : "No se pudo cargar la información financiera.",
          );
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [dias, attempt]);

  const guardar = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!form.monto.trim() || !form.concepto.trim()) {
      setError("Escribe un monto y un concepto.");
      return;
    }
    setSaving(true);
    setError(null);
    setNotice(null);
    try {
      const resultado = await api.createFinanceTransaction({
        ...form,
        monto: form.monto.trim(),
        concepto: form.concepto.trim(),
        fecha: form.fecha || undefined,
        categoria: form.categoria?.trim() || undefined,
      });
      setNotice(
        `Movimiento guardado. Sincronización: ${resultado.sync}.`,
      );
      setForm({
        tipo: form.tipo,
        monto: "",
        concepto: "",
        fecha: "",
        categoria: "",
      });
      setAttempt((value) => value + 1);
    } catch (cause) {
      setError(
        cause instanceof Error ? cause.message : "No se pudo guardar el movimiento.",
      );
    } finally {
      setSaving(false);
    }
  };

  const guardarEdicion = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!edicion) return;
    const cambios: UpdateFinanceInput = { ...edicion.valores };
    if (cambios.monto !== undefined) cambios.monto = cambios.monto.trim();
    if (cambios.concepto !== undefined) cambios.concepto = cambios.concepto.trim();
    if (!cambios.monto || !cambios.concepto) {
      setError("El monto y el concepto no pueden quedar vacíos.");
      return;
    }
    setSaving(true);
    setError(null);
    setNotice(null);
    try {
      const resultado = await api.updateFinanceTransaction(edicion.id, cambios);
      setNotice(`Movimiento corregido. Sincronización: ${resultado.sync}.`);
      setEdicion(null);
      setAttempt((value) => value + 1);
    } catch (cause) {
      setError(
        cause instanceof Error ? cause.message : "No se pudo corregir el movimiento.",
      );
    } finally {
      setSaving(false);
    }
  };

  const eliminar = async (movimiento: FinanceTransaction) => {
    if (!window.confirm(`¿Eliminar "${movimiento.concepto}"?`)) return;
    setError(null);
    setNotice(null);
    try {
      const resultado = await api.deleteFinanceTransaction(movimiento.id);
      setNotice(`Movimiento eliminado. Sincronización: ${resultado.sync}.`);
      setAttempt((value) => value + 1);
    } catch (cause) {
      setError(
        cause instanceof Error ? cause.message : "No se pudo eliminar el movimiento.",
      );
    }
  };

  const analizarImportacion = async (texto: string, nombre: string) => {
    setImporting(true);
    setError(null);
    setNotice(null);
    try {
      setImportPreview(await api.analyzeFinanceImport(texto, nombre));
    } catch (cause) {
      setImportPreview(null);
      setError(
        cause instanceof Error ? cause.message : "No pude analizar el archivo.",
      );
    } finally {
      setImporting(false);
    }
  };

  const analizarArchivo = async (event: ChangeEvent<HTMLInputElement>) => {
    const archivo = event.target.files?.[0];
    if (!archivo) return;
    setImportText("");
    await analizarImportacion(await archivo.text(), archivo.name);
    event.target.value = "";
  };

  const actualizarFilaImportada = (
    indice: number,
    cambios: Partial<FinanceImportRow>,
  ) => {
    setImportPreview((actual) =>
      actual
        ? {
            ...actual,
            movimientos: actual.movimientos.map((fila) =>
              fila.indice === indice ? { ...fila, ...cambios } : fila,
            ),
          }
        : actual,
    );
  };

  const importarSeleccionados = async () => {
    const seleccionados = (importPreview?.movimientos ?? []).filter(
      (fila) => fila.seleccionado && !fila.estado.startsWith("duplicado"),
    );
    if (!seleccionados.length) {
      setError("Selecciona al menos un movimiento nuevo.");
      return;
    }
    setImporting(true);
    setError(null);
    setNotice(null);
    try {
      const resultado = await api.importFinanceRows(seleccionados);
      setNotice(
        `Importados ${resultado.creados.length} movimiento(s). ` +
          `Omitidos ${resultado.omitidos.length}. ` +
          `Errores ${resultado.errores.length}.`,
      );
      setImportPreview(null);
      setImportText("");
      setImportOpen(false);
      setAttempt((value) => value + 1);
    } catch (cause) {
      setError(
        cause instanceof Error ? cause.message : "No pude importar los movimientos.",
      );
    } finally {
      setImporting(false);
    }
  };

  const reintentar = async () => {
    setError(null);
    setNotice(null);
    try {
      const resultados = await api.retryFinanceSync();
      setNotice(
        resultados.length
          ? `Se reintentaron ${resultados.length} movimiento(s).`
          : "No hay movimientos pendientes.",
      );
      setAttempt((value) => value + 1);
    } catch (cause) {
      setError(
        cause instanceof Error ? cause.message : "No se pudo sincronizar con Notion.",
      );
    }
  };

  const maxDiario = Math.max(
    1,
    ...(data?.por_dia.map((dia) => Math.max(dia.ingresos, dia.gastos)) ?? []),
  );
  const coloresPie = ["#5b4b9a", "#2f7d58", "#a66a1f", "#2f67a8", "#a83b5e", "#7d8f5c", "#8a6b4b"];
  const totalCategorias = data?.por_categoria.reduce((total, item) => total + item.monto, 0) ?? 0;
  let inicioPie = 0;
  const segmentosPie = (data?.por_categoria ?? []).map((item, index) => {
    const porcentaje = totalCategorias ? (item.monto / totalCategorias) * 100 : 0;
    const segmento = { ...item, color: coloresPie[index % coloresPie.length], porcentaje, inicio: inicioPie, fin: inicioPie + porcentaje };
    inicioPie += porcentaje;
    return segmento;
  });
  const fondoPie = segmentosPie.length
    ? `conic-gradient(${segmentosPie.map((segmento) => `${segmento.color} ${segmento.inicio}% ${segmento.fin}%`).join(", ")})`
    : "conic-gradient(var(--surface-3) 0% 100%)";

  return (
    <section className="analytics-page finance-page">
      <header className="agenda-hero">
        <div>
          <small>DATOS DE TU ESPACIO</small>
          <h1>
            <Wallet size={22} /> Finanzas
          </h1>
          <p>Registra movimientos y visualiza tu dinero en tiempo real.</p>
        </div>
        <div className="agenda-hero-actions">
          <button
            className="ghost-button"
            onClick={() => void reintentar()}
            disabled={loading}
            title="Reintentar sincronización con Notion"
          >
            <RefreshCw size={14} /> Sincronizar
          </button>
          <button
            className="ghost-button"
            onClick={() => setAttempt((value) => value + 1)}
            disabled={loading}
          >
            <RefreshCw size={14} /> Actualizar
          </button>
        </div>
      </header>

      {notice && <div className="finance-notice">{notice}</div>}
      {error && (
        <div className="agenda-state error" role="alert">
          <span>{error}</span>
          <button onClick={() => setAttempt((value) => value + 1)}>
            <RefreshCw size={14} /> Reintentar
          </button>
        </div>
      )}

      <section className="analytics-section">
        <header className="section-heading">
          <div>
            <small>MOVIMIENTO RÁPIDO</small>
            <h2>
              <Plus size={15} /> Registrar
            </h2>
          </div>
        </header>
        <form className="finance-form" onSubmit={(event) => void guardar(event)}>
          <label>
            Tipo
            <select
              value={form.tipo}
              onChange={(event) =>
                setForm({
                  ...form,
                  tipo: event.target.value as "gasto" | "ingreso",
                })
              }
            >
              <option value="gasto">Gasto</option>
              <option value="ingreso">Ingreso</option>
            </select>
          </label>
          <label>
            Monto
            <input
              value={form.monto}
              onChange={(event) => setForm({ ...form, monto: event.target.value })}
              placeholder="250"
              inputMode="decimal"
            />
          </label>
          <label>
            Concepto
            <input
              value={form.concepto}
              onChange={(event) => setForm({ ...form, concepto: event.target.value })}
              placeholder="Comida, sueldo, taxi..."
            />
          </label>
          <label>
            Fecha
            <input
              type="date"
              value={form.fecha ?? ""}
              onChange={(event) => setForm({ ...form, fecha: event.target.value })}
            />
          </label>
          <label>
            Categoría
            <input
              value={form.categoria ?? ""}
              onChange={(event) => setForm({ ...form, categoria: event.target.value })}
              placeholder="Opcional"
            />
          </label>
          <button className="primary-button" type="submit" disabled={saving}>
            {saving ? <LoaderCircle size={14} className="spin" /> : <Plus size={14} />}
            Guardar
          </button>
        </form>
      </section>

      <section className="analytics-section finance-import-section">
        <header className="section-heading">
          <div>
            <small>IMPORTAR</small>
            <h2>
              <Upload size={15} /> CSV de Santander
            </h2>
          </div>
          <button
            className="ghost-button"
            type="button"
            onClick={() => setImportOpen((abierto) => !abierto)}
          >
            {importOpen ? "Ocultar" : "Importar movimientos"}
          </button>
        </header>
        {importOpen && (
          <>
            <div className="finance-import-controls">
              <input
                ref={importFileRef}
                className="visually-hidden"
                type="file"
                accept=".csv,text/csv,text/plain"
                onChange={(event) => void analizarArchivo(event)}
              />
              <button
                className="ghost-button"
                type="button"
                onClick={() => importFileRef.current?.click()}
                disabled={importing}
              >
                Elegir archivo
              </button>
              <span>o pega el contenido del CSV</span>
              <button
                className="primary-button"
                type="button"
                disabled={!importText.trim() || importing}
                onClick={() => void analizarImportacion(importText, "pegado.txt")}
              >
                {importing ? <LoaderCircle size={14} className="spin" /> : <Upload size={14} />}
                Analizar texto
              </button>
            </div>
            <textarea
              className="finance-import-text"
              value={importText}
              onChange={(event) => setImportText(event.target.value)}
              placeholder="FECHA,HORA,SUCURSAL,CONCEPTO,RETIRO,DEPOSITO,SALDO,REFERENCIA..."
              rows={4}
            />
            {importPreview && (
              <>
                <div className="finance-import-summary">
                  <span>
                    {importPreview.metadata.registros_encontrados} fila(s) leída(s)
                  </span>
                  <span>{importPreview.resumen.nuevos} nuevo(s)</span>
                  <span>{importPreview.resumen.posibles} posible(s)</span>
                  <span>{importPreview.resumen.duplicados} duplicado(s)</span>
                  {importPreview.metadata.advertencias.map((aviso) => (
                    <span key={aviso}>{aviso}</span>
                  ))}
                </div>
                <div className="table-scroll">
                  <table className="ranking-table finance-table import-table">
                    <thead>
                      <tr>
                        <th />
                        <th>Fecha</th>
                        <th>Concepto</th>
                        <th>Categoría</th>
                        <th>Monto</th>
                        <th>Estado</th>
                      </tr>
                    </thead>
                    <tbody>
                      {importPreview.movimientos.map((fila) => {
                        const categorias = Array.from(
                          new Set([...CATEGORIAS_FINANZAS, fila.categoria]),
                        );
                        const etiqueta =
                          fila.estado === "nuevo"
                            ? "Nuevo"
                            : fila.estado === "posible_duplicado"
                              ? "Posible duplicado"
                              : fila.estado === "duplicado_interno"
                                ? "Duplicado en CSV"
                                : "Duplicado";
                        return (
                          <tr key={fila.indice}>
                            <td>
                              <input
                                type="checkbox"
                                checked={fila.seleccionado}
                                disabled={fila.estado.startsWith("duplicado")}
                                onChange={(event) =>
                                  actualizarFilaImportada(fila.indice, {
                                    seleccionado: event.target.checked,
                                  })
                                }
                                aria-label={`Importar ${fila.concepto}`}
                              />
                            </td>
                            <td>{fila.fecha}</td>
                            <td>
                              <input
                                className="import-cell-input"
                                value={fila.concepto}
                                onChange={(event) =>
                                  actualizarFilaImportada(fila.indice, {
                                    concepto: event.target.value,
                                  })
                                }
                              />
                              <small className="import-motivo">
                                {fila.duplicado_de ? fila.motivo : fila.referencia}
                              </small>
                            </td>
                            <td>
                              <select
                                className="import-cell-select"
                                value={fila.categoria}
                                onChange={(event) =>
                                  actualizarFilaImportada(fila.indice, {
                                    categoria: event.target.value,
                                  })
                                }
                              >
                                {categorias.map((categoria) => (
                                  <option key={categoria} value={categoria}>
                                    {categoria}
                                  </option>
                                ))}
                              </select>
                            </td>
                            <td>{money(fila.monto_centavos / 100)}</td>
                            <td>
                              <span
                                className={`sync-pill ${fila.estado === "nuevo" ? "ok" : "pending"}`}
                              >
                                {etiqueta}
                              </span>
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
                <div className="finance-import-actions">
                  <button
                    className="primary-button"
                    type="button"
                    disabled={
                      importing ||
                      !importPreview.movimientos.some(
                        (fila) =>
                          fila.seleccionado && !fila.estado.startsWith("duplicado"),
                      )
                    }
                    onClick={() => void importarSeleccionados()}
                  >
                    {importing ? (
                      <LoaderCircle size={14} className="spin" />
                    ) : (
                      <Upload size={14} />
                    )}
                    Importar seleccionados
                  </button>
                  <button
                    className="ghost-button"
                    type="button"
                    onClick={() => setImportPreview(null)}
                  >
                    Descartar vista previa
                  </button>
                </div>
              </>
            )}
            {importPreview?.errores.map((errorFila) => (
              <p className="finance-import-error" key={errorFila.fila}>
                Fila {errorFila.fila}: {errorFila.motivo}
              </p>
            ))}
          </>
        )}
      </section>

      {dashboard && (
        <section className="analytics-section">
          <header className="section-heading">
            <div>
              <small>PANORAMA</small>
              <h2>
                <LayoutDashboard size={15} /> Tu espacio completo
              </h2>
            </div>
            <span className="analytics-period">{dashboard.periodo.dias} días</span>
          </header>
          <div className="analytics-stats">
            <Stat value={dashboard.tareas.programadas} label="Tareas" />
            <Stat
              value={dashboard.tareas.completadas}
              label="Completadas"
              tone="green"
            />
            <Stat value={dashboard.habitos.habitos.length} label="Hábitos" />
            <Stat
              value={dashboard.habitos.consistencia}
              label="Constancia"
              tone="violet"
              suffix="%"
            />
            <Stat
              value={dashboard.finanzas.movimientos}
              label="Movimientos"
              tone="amber"
            />
          </div>
        </section>
      )}

      {loading ? (
        <div className="agenda-state">
          <LoaderCircle size={18} className="spin" /> Calculando finanzas...
        </div>
      ) : data ? (
        <>
          <section className="analytics-section">
            <header className="section-heading">
              <div>
                <small>RESUMEN</small>
                <h2>
                  <TrendingUp size={15} /> {data.moneda}
                </h2>
              </div>
              <div className="period-switch" role="group" aria-label="Periodo financiero">
                {([7, 30, 90] as const).map((value) => (
                  <button
                    key={value}
                    className={dias === value ? "active" : ""}
                    onClick={() => setDias(value)}
                  >
                    {value} días
                  </button>
                ))}
              </div>
            </header>
            <div className="analytics-stats">
              <Stat value={money(data.ingresos)} label="Ingresos" tone="green" />
              <Stat value={money(data.gastos)} label="Gastos" tone="amber" />
              <Stat
                value={money(data.neto)}
                label="Neto"
                tone={data.neto >= 0 ? "green" : "violet"}
              />
              <Stat
                value={data.tasa_ahorro}
                label="Ahorro"
                tone="violet"
                suffix="%"
              />
              <Stat value={data.movimientos} label="Movimientos" />
            </div>
            <div className="finance-charts">
              <div className="chart-card">
                <h3>
                  <Activity size={14} /> Ingresos y gastos por día
                </h3>
                <div className="bars-chart" aria-label="Ingresos y gastos por día">
                  {data.por_dia.map((dia) => (
                    <div
                      className="bars-column"
                      key={dia.fecha}
                      title={`${shortDate(dia.fecha)} · Ingresos ${money(dia.ingresos)} · Gastos ${money(dia.gastos)}`}
                    >
                      <span
                        className="bars-fill income"
                        style={{ height: `${(dia.ingresos / maxDiario) * 100}%` }}
                      />
                      <span
                        className="bars-fill expense"
                        style={{ height: `${(dia.gastos / maxDiario) * 100}%` }}
                      />
                      {dias <= 7 && <small>{shortWeekday(dia.fecha)}</small>}
                    </div>
                  ))}
                </div>
                <div className="finance-legend">
                  <span><i className="income" /> Ingresos</span>
                  <span><i className="expense" /> Gastos</span>
                </div>
              </div>
              <div className="chart-card">
                <h3>
                  <BarChart3 size={14} /> Gastos por categoría
                </h3>
                {data.por_categoria.length ? (
                  <div className="category-pie-layout">
                    <div className="category-pie" role="img" aria-label={`Gráfica circular de gastos por categoría, ${money(totalCategorias)} en total`} style={{ background: fondoPie }}>
                      <div className="category-pie-center"><strong>{data.por_categoria.length}</strong><small>categorías</small></div>
                    </div>
                    <div className="category-pie-legend">
                      {segmentosPie.map((item) => (
                        <div className="category-pie-item" key={item.categoria} title={`${money(item.monto)} · ${item.porcentaje.toFixed(1)}%`}>
                          <i style={{ background: item.color }} />
                          <span>{item.categoria}</span>
                          <b>{money(item.monto)}</b>
                        </div>
                      ))}
                    </div>
                  </div>
                ) : (
                  <p className="empty-inline">Sin gastos en este periodo.</p>
                )}
              </div>
            </div>
            <Notes notas={data.notas} />
          </section>

          <section className="analytics-section">
            <header className="section-heading">
              <div>
                <small>HISTORIAL</small>
                <h2>
                  <Inbox size={15} /> Movimientos recientes
                </h2>
              </div>
              {data.pendientes_sync > 0 && (
                <span className="analytics-period">
                  {data.pendientes_sync} pendiente(s)
                </span>
              )}
            </header>
            {edicion && (
              <form className="finance-form finance-edit" onSubmit={(event) => void guardarEdicion(event)}>
                <label>
                  Tipo
                  <select
                    value={edicion.valores.tipo ?? "gasto"}
                    onChange={(event) =>
                      setEdicion({
                        ...edicion,
                        valores: {
                          ...edicion.valores,
                          tipo: event.target.value as "gasto" | "ingreso",
                        },
                      })
                    }
                  >
                    <option value="gasto">Gasto</option>
                    <option value="ingreso">Ingreso</option>
                  </select>
                </label>
                <label>
                  Monto
                  <input
                    value={edicion.valores.monto ?? ""}
                    onChange={(event) =>
                      setEdicion({
                        ...edicion,
                        valores: { ...edicion.valores, monto: event.target.value },
                      })
                    }
                    inputMode="decimal"
                  />
                </label>
                <label>
                  Concepto
                  <input
                    value={edicion.valores.concepto ?? ""}
                    onChange={(event) =>
                      setEdicion({
                        ...edicion,
                        valores: { ...edicion.valores, concepto: event.target.value },
                      })
                    }
                  />
                </label>
                <label>
                  Fecha
                  <input
                    type="date"
                    value={edicion.valores.fecha ?? ""}
                    onChange={(event) =>
                      setEdicion({
                        ...edicion,
                        valores: { ...edicion.valores, fecha: event.target.value },
                      })
                    }
                  />
                </label>
                <label>
                  Categoría
                  <input
                    value={edicion.valores.categoria ?? ""}
                    onChange={(event) =>
                      setEdicion({
                        ...edicion,
                        valores: { ...edicion.valores, categoria: event.target.value },
                      })
                    }
                  />
                </label>
                <button className="primary-button" type="submit" disabled={saving}>
                  {saving ? <LoaderCircle size={14} className="spin" /> : <Check size={14} />}
                  Guardar
                </button>
                <button
                  className="ghost-button"
                  type="button"
                  onClick={() => setEdicion(null)}
                >
                  Cancelar
                </button>
              </form>
            )}
            {movimientos.length ? (
              <div className="table-scroll">
                <table className="ranking-table finance-table">
                  <thead>
                    <tr>
                      <th>Fecha</th>
                      <th>Concepto</th>
                      <th>Categoría</th>
                      <th>Tipo</th>
                      <th>Monto</th>
                      <th>Notion</th>
                      <th />
                    </tr>
                  </thead>
                  <tbody>
                    {movimientos.map((movimiento) => (
                      <tr key={movimiento.id}>
                        <td>{shortDate(movimiento.fecha)}</td>
                        <td>{movimiento.concepto}</td>
                        <td>{movimiento.categoria}</td>
                        <td>{capitalize(movimiento.tipo)}</td>
                        <td>{money(movimiento.monto_centavos / 100)}</td>
                        <td>
                          <span
                            className={`sync-pill ${movimiento.sync_state === "sincronizado" ? "ok" : "pending"}`}
                          >
                            {movimiento.sync_state === "sincronizado"
                              ? "Sincronizado"
                              : "Pendiente"}
                          </span>
                        </td>
                        <td>
                          <div className="finance-actions">
                            <button
                              className="icon-button"
                              onClick={() =>
                                setEdicion({
                                  id: movimiento.id,
                                  valores: {
                                    tipo: movimiento.tipo,
                                    monto: (movimiento.monto_centavos / 100).toString(),
                                    concepto: movimiento.concepto,
                                    fecha: movimiento.fecha.slice(0, 10),
                                    categoria: movimiento.categoria,
                                  },
                                })
                              }
                              aria-label={`Corregir ${movimiento.concepto}`}
                              title="Corregir movimiento"
                            >
                              <Settings2 size={14} />
                            </button>
                            <button
                              className="icon-button danger"
                              onClick={() => void eliminar(movimiento)}
                              aria-label={`Eliminar ${movimiento.concepto}`}
                              title="Eliminar movimiento"
                            >
                              <Trash2 size={14} />
                            </button>
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <div className="empty-state">
                <Inbox size={26} />
                <h2>Sin movimientos</h2>
                <p>Registra tu primer gasto o ingreso para ver tus tendencias.</p>
              </div>
            )}
          </section>
        </>
      ) : (
        <div className="empty-state">
          <Inbox size={26} />
          <h2>Sin datos financieros</h2>
          <p>No hay información disponible para este periodo.</p>
        </div>
      )}
    </section>
  );
}

function AnalyticsPage() {
  const [dias, setDias] = useState<7 | 30 | 90>(7);
  const [tasks, setTasks] = useState<TaskAnalytics | null>(null);
  const [habits, setHabits] = useState<HabitAnalytics | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError(null);
    Promise.all([api.analyticsTasks(dias), api.analyticsHabits(30)])
      .then(([taskData, habitData]) => {
        if (active) {
          setTasks(taskData);
          setHabits(habitData);
        }
      })
      .catch((cause) => {
        if (active) {
          setError(
            cause instanceof Error ? cause.message : "No se pudo cargar la analítica.",
          );
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [dias, attempt]);

  const maxDiario = Math.max(
    1,
    ...(tasks?.por_dia.map((dia) => dia.completadas) ?? []),
  );
  const maxComparacion = Math.max(
    1,
    tasks?.comparacion.actual ?? 0,
    tasks?.comparacion.anterior ?? 0,
  );

  return (
    <section className="analytics-page">
      <header className="agenda-hero">
        <div>
          <small>DATOS DE TU ESPACIO</small>
          <h1>
            <BarChart3 size={22} /> Analítica
          </h1>
          <p>Comprende tu ritmo y detecta dónde puedes mejorar.</p>
        </div>
        <div className="agenda-hero-actions">
          <button
            className="ghost-button"
            onClick={() => setAttempt((value) => value + 1)}
            disabled={loading}
          >
            <RefreshCw size={14} /> Actualizar
          </button>
        </div>
      </header>

      {loading ? (
        <div className="agenda-state">
          <LoaderCircle size={18} className="spin" /> Calculando analítica...
        </div>
      ) : error ? (
        <div className="agenda-state error" role="alert">
          <span>{error}</span>
          <button onClick={() => setAttempt((value) => value + 1)}>
            <RefreshCw size={14} /> Reintentar
          </button>
        </div>
      ) : (
        <>
          <section className="analytics-section">
            <header className="section-heading">
              <div>
                <small>TAREAS</small>
                <h2>
                  <Activity size={15} /> Rendimiento
                </h2>
              </div>
              <div className="period-switch" role="group" aria-label="Periodo de análisis">
                {([7, 30, 90] as const).map((value) => (
                  <button
                    key={value}
                    className={dias === value ? "active" : ""}
                    onClick={() => setDias(value)}
                  >
                    {value} días
                  </button>
                ))}
              </div>
            </header>
            {tasks ? (
              <>
                <div className="analytics-stats">
                  <Stat value={tasks.programadas} label="Programadas" />
                  <Stat value={tasks.completadas} label="Completadas" tone="green" />
                  <Stat value={tasks.pendientes} label="Pendientes" tone="violet" />
                  <Stat value={tasks.vencidas} label="Vencidas" tone="amber" />
                  <Stat
                    value={tasks.porcentaje}
                    label="Porcentaje"
                    tone="green"
                    suffix="%"
                  />
                </div>
                <div className="analytics-columns">
                  <div className="chart-card">
                    <h3>
                      <TrendingUp size={14} /> Completadas por día
                    </h3>
                    <div className="bars-chart" aria-label="Completadas por día">
                      {tasks.por_dia.map((dia) => (
                        <div
                          className="bars-column"
                          key={dia.fecha}
                          title={`${shortDate(dia.fecha)} · ${dia.completadas} completadas`}
                        >
                          <span
                            className="bars-fill"
                            style={{ height: `${(dia.completadas / maxDiario) * 100}%` }}
                          />
                          {dias <= 7 && <small>{shortWeekday(dia.fecha)}</small>}
                        </div>
                      ))}
                    </div>
                    <div className="chart-axis">
                      <span>{shortDate(tasks.periodo.inicio)}</span>
                      <span>{shortDate(tasks.periodo.fin)}</span>
                    </div>
                  </div>
                  <div className="chart-card">
                    <h3>
                      <BarChart3 size={14} /> Comparación de periodos
                    </h3>
                    <ComparisonBar
                      label="Actual"
                      value={tasks.comparacion.actual}
                      max={maxComparacion}
                      tone="violet"
                    />
                    <ComparisonBar
                      label="Anterior"
                      value={tasks.comparacion.anterior}
                      max={maxComparacion}
                      tone="muted"
                    />
                    <p className="compare-note">
                      {tasks.comparacion.actual >= tasks.comparacion.anterior
                        ? `Vas ${tasks.comparacion.actual - tasks.comparacion.anterior} finalizaciones por encima del periodo anterior.`
                        : `${tasks.comparacion.anterior - tasks.comparacion.actual} finalizaciones por debajo del periodo anterior.`}
                    </p>
                  </div>
                </div>
                {!tasks.historial_suficiente && <Notes notas={tasks.notas} />}
              </>
            ) : (
              <div className="empty-state">
                <Inbox size={26} />
                <h2>Sin datos de tareas</h2>
                <p>No hay información disponible para este periodo.</p>
              </div>
            )}
          </section>

          <section className="analytics-section">
            <header className="section-heading">
              <div>
                <small>HÁBITOS</small>
                <h2>
                  <Flame size={15} /> Constancia
                </h2>
              </div>
              {habits && <span className="analytics-period">{habits.periodo.dias} días</span>}
            </header>
            {habits && habits.habitos.length ? (
              <>
                <div className="analytics-stats">
                  <Stat
                    value={habits.consistencia}
                    label="Consistencia"
                    tone="green"
                    suffix="%"
                  />
                  <Stat value={habits.habitos.length} label="Hábitos activos" />
                  <Stat
                    value={habits.mejor_dia?.completados ?? 0}
                    label="Mejor día"
                    tone="amber"
                  />
                </div>
                {habits.mejor_dia && (
                  <p className="best-day">
                    Mejor día: {shortDate(habits.mejor_dia.fecha)} con{" "}
                    {habits.mejor_dia.completados} cumplimientos registrados.
                  </p>
                )}
                <div className="chart-card ranking-card">
                  <h3>
                    <Flame size={14} /> Rachas por hábito
                  </h3>
                  <div className="table-scroll">
                    <table className="ranking-table">
                      <thead>
                        <tr>
                          <th>Hábito</th>
                          <th>Actual</th>
                          <th>Máxima</th>
                          <th>Periodo</th>
                          <th>Cumplimiento</th>
                        </tr>
                      </thead>
                      <tbody>
                        {habits.habitos.map((habit) => (
                          <tr key={habit.id}>
                            <td>{habit.nombre}</td>
                            <td>{habit.estadisticas.racha_actual}</td>
                            <td>{habit.estadisticas.racha_maxima}</td>
                            <td>{habit.actual}</td>
                            <td>{habit.estadisticas.porcentaje}%</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
                <div className="chart-card heatmap-card">
                  <h3>
                    <Target size={14} /> Heatmap de cumplimiento
                  </h3>
                  <div className="table-scroll">
                    <div className="heatmap-list">
                      {habits.habitos.map((habit) => (
                        <div className="heatmap-row" key={habit.id}>
                          <span className="heatmap-label" title={habit.nombre}>
                            {habit.nombre}
                          </span>
                          <div className="heatmap-cells">
                            {habit.heatmap.map((cell) => (
                              <span
                                key={cell.fecha}
                                className={`heatmap-cell level-${cell.nivel > 0 ? 1 : 0}`}
                                title={`${shortDate(cell.fecha)} · ${cell.nivel > 0 ? "cumplido" : "sin registrar"}`}
                              />
                            ))}
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                  <div className="heatmap-legend">
                    <span>Menos</span>
                    <i className="heatmap-cell level-0" />
                    <i className="heatmap-cell level-1" />
                    <span>Más</span>
                  </div>
                </div>
                <Notes notas={habits.notas} />
              </>
            ) : (
              <div className="empty-state">
                <Inbox size={26} />
                <h2>Sin datos de hábitos</h2>
                <p>Crea hábitos y registra cumplimientos para ver tu constancia.</p>
              </div>
            )}
          </section>
        </>
      )}
    </section>
  );
}
