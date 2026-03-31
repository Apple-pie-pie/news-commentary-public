import { FormEvent, useEffect, useMemo, useRef, useState } from "react";

type NewsItem = {
  article_id: number | null;
  cluster_id: string;
  title: string;
  summary: string;
  source: string;
  category: string;
  publish_time: string | null;
  importance_score: number;
  sentiment_score: number;
  cluster_size: number;
  detail_url: string | null;
  preview: string;
};

type DailyPayload = {
  date: string | null;
  latest_date: string | null;
  available_dates: string[];
  is_latest: boolean;
  news_items: NewsItem[];
  images: Array<{ name: string; url: string }>;
  report: {
    markdown: string;
    source: string | null;
    label?: string | null;
    status?: "ready" | "pending" | "missing";
    generated_from?: string | null;
  };
  digest: { markdown: string; source: string | null };
  run: {
    run_id: string | null;
    window_start: string | null;
    window_end: string | null;
    status: string;
  };
};

type CoveragePayload = {
  window_days: number;
  anchor_date: string;
  selected_date: string | null;
  latest_date: string | null;
  recent_dates: string[];
  available_dates: string[];
  missing_dates: string[];
  covered_count: number;
  missing_count: number;
  has_gap: boolean;
};

type RunResult = {
  run_id: string;
  report_date: string;
  fetched: number;
  reported: number;
};

type RunMissingResult = {
  status: string;
  completed_dates: string[];
  failed_dates: Array<{ date: string; error: string; type: string }>;
  latest_completed_date: string | null;
  latest_available_date: string | null;
};

type PipelineTaskSummary = {
  task_id: string;
  requested_date: string | null;
  upload_cos: boolean;
  send_email: boolean;
  status: "queued" | "running" | "succeeded" | "failed";
  enqueued_at: string;
  started_at: string | null;
  finished_at: string | null;
  current_stage: string | null;
  current_stage_label: string | null;
  stage_index: number;
  stage_total: number;
  progress: number;
  error: string | null;
  exit_code: number | null;
  queue_position: number | null;
  log_count: number;
};

type PipelineStatusPayload = {
  active_task: PipelineTaskSummary | null;
  queued_tasks: PipelineTaskSummary[];
  last_task: PipelineTaskSummary | null;
  worker_busy: boolean;
  queue_size: number;
};

type PipelineLogEntry = {
  index: number;
  timestamp: string;
  kind: "stage" | "info" | "error" | "command";
  text: string;
};

type PipelineLogsPayload = {
  task: PipelineTaskSummary | null;
  lines: PipelineLogEntry[];
};

type CreatePipelineTaskResult = {
  accepted: boolean;
  task: PipelineTaskSummary;
  message: string;
};

type ArticleDetail = {
  article_id: number | null;
  title: string;
  title_original: string;
  summary: string;
  body: string;
  body_zh_cn: string;
  body_original: string;
  body_preview: string;
  source: string;
  category: string;
  cluster_id: string;
  importance_score: number;
  sentiment_score: number;
  publish_time: string | null;
  fetch_time: string | null;
  source_url: string;
  html_url: string;
};

type ChatMode = "contextual" | "general";

type ChatMessage = {
  role: "user" | "assistant";
  content: string;
};

const API_BASE =
  (import.meta.env.VITE_API_BASE as string | undefined)?.replace(/\/$/, "") ??
  (import.meta.env.DEV ? "http://127.0.0.1:8000" : window.location.origin.replace(/\/$/, ""));
const WEEK_LABELS = ["一", "二", "三", "四", "五", "六", "日"];

function formatDateLabel(value: string | null): string {
  if (!value) {
    return "暂无日期";
  }
  return new Intl.DateTimeFormat("zh-CN", {
    month: "long",
    day: "numeric",
    weekday: "long",
  }).format(new Date(value));
}

function formatTime(value: string | null): string {
  if (!value) {
    return "时间未知";
  }
  return new Intl.DateTimeFormat("zh-CN", {
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  }).format(new Date(value));
}

function formatIsoLabel(value: string): string {
  return new Intl.DateTimeFormat("zh-CN", {
    month: "2-digit",
    day: "2-digit",
  }).format(new Date(value));
}

function formatTimestampLabel(value: string | null): string {
  if (!value) {
    return "暂无";
  }
  return new Intl.DateTimeFormat("zh-CN", {
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  }).format(new Date(value));
}

function createMonthGrid(anchor: Date): Date[] {
  const firstDay = new Date(anchor.getFullYear(), anchor.getMonth(), 1);
  const offset = (firstDay.getDay() + 6) % 7;
  const gridStart = new Date(firstDay);
  gridStart.setDate(firstDay.getDate() - offset);

  return Array.from({ length: 42 }, (_, index) => {
    const value = new Date(gridStart);
    value.setDate(gridStart.getDate() + index);
    return value;
  });
}

function clampParagraphs(markdown: string): string[] {
  return markdown
    .split(/\n\s*\n/)
    .map((block) => block.replace(/^#+\s*/gm, "").trim())
    .filter(Boolean)
    .slice(0, 18);
}

function stripMarkdown(value: string): string {
  return value
    .replace(/^#{1,6}\s*/gm, "")
    .replace(/\*\*(.*?)\*\*/g, "$1")
    .replace(/\*(.*?)\*/g, "$1")
    .replace(/`([^`]+)`/g, "$1")
    .replace(/\[(.*?)\]\((.*?)\)/g, "$1")
    .replace(/^>\s*/gm, "")
    .trim();
}

function extractReportTitle(markdown: string): string {
  const heading = markdown
    .split(/\r?\n/)
    .map((line) => line.trim())
    .find((line) => line.startsWith("#") || line.length > 0);

  const cleaned = stripMarkdown(heading ?? "");
  return cleaned || "深度分析终稿";
}

function extractReportExcerpt(markdown: string): string {
  const paragraph = markdown
    .split(/\n\s*\n/)
    .map((block) => stripMarkdown(block))
    .find((block) => block && block !== extractReportTitle(markdown));
  return paragraph || "点击进入查看完整深度分析。";
}

function buildBrowseHref(date: string | null, isAllView: boolean): string {
  const params = new URLSearchParams();
  if (isAllView) {
    params.set("view", "all");
  }
  if (date) {
    params.set("date", date);
  }
  const query = params.toString();
  return query ? `/?${query}` : "/";
}

function buildArticleHref(item: NewsItem, date: string | null, isAllView: boolean): string {
  const params = new URLSearchParams();
  params.set("articleCluster", item.cluster_id);
  if (item.article_id !== null) {
    params.set("articleId", String(item.article_id));
  }
  if (date) {
    params.set("date", date);
  }
  if (isAllView) {
    params.set("view", "all");
  }
  return `/?${params.toString()}`;
}

function buildReportHref(date: string | null, isAllView: boolean): string {
  const params = new URLSearchParams();
  params.set("report", "1");
  if (date) {
    params.set("date", date);
  }
  if (isAllView) {
    params.set("view", "all");
  }
  return `/?${params.toString()}`;
}

function shouldShowBadge(value: string | null | undefined): boolean {
  const normalized = (value ?? "").trim().toLowerCase();
  return Boolean(normalized && normalized !== "unknown" && normalized !== "all");
}

function getPipelineStatusLabel(status: PipelineTaskSummary["status"] | undefined): string {
  switch (status) {
    case "queued":
      return "排队中";
    case "running":
      return "运行中";
    case "succeeded":
      return "已完成";
    case "failed":
      return "失败";
    default:
      return "待启动";
  }
}

function getPipelineStatusTone(status: PipelineTaskSummary["status"] | undefined): string {
  switch (status) {
    case "running":
      return "running";
    case "succeeded":
      return "ok";
    case "failed":
      return "warn";
    case "queued":
      return "pending";
    default:
      return "muted";
  }
}

function describePipelineTask(task: PipelineTaskSummary | null, queueSize: number): string {
  if (!task) {
    return "从页面里直接启动完整 step1 + step2 + step3 流水线，并实时查看阶段进度与最近 500 条终端输出。";
  }

  if (task.status === "queued") {
    return task.queue_position
      ? `任务已进入队列，前面还有 ${task.queue_position} 个任务待执行。`
      : "任务已进入队列，等待 worker 接手执行。";
  }

  if (task.status === "running") {
    return `当前阶段：${task.current_stage_label ?? "准备启动"}。队列里还剩 ${queueSize} 个任务。`;
  }

  if (task.status === "succeeded") {
    return `最近一次完整流水线已完成，共写入 ${task.log_count} 条终端输出。`;
  }

  return task.error ?? "最近一次完整流水线执行失败。";
}

export default function App() {
  const url = new URL(window.location.href);
  const isAllView = url.searchParams.get("view") === "all";
  const requestedDate = url.searchParams.get("date");
  const requestedArticleCluster = url.searchParams.get("articleCluster");
  const requestedArticleId = url.searchParams.get("articleId");
  const requestedArticleDate = url.searchParams.get("articleDate");
  const isReportView = url.searchParams.get("report") === "1";
  const isArticleView = Boolean(requestedArticleCluster);
  const contextDate = requestedDate ?? requestedArticleDate;
  const browseHref = buildBrowseHref(contextDate, isAllView);
  const [daily, setDaily] = useState<DailyPayload | null>(null);
  const [selectedDate, setSelectedDate] = useState<string | null>(null);
  const [displayMonth, setDisplayMonth] = useState<Date>(new Date());
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [coverage, setCoverage] = useState<CoveragePayload | null>(null);
  const [coverageLoading, setCoverageLoading] = useState(true);
  const [selectedArticle, setSelectedArticle] = useState<ArticleDetail | null>(null);
  const [articleLoading, setArticleLoading] = useState(false);
  const [runDateInput, setRunDateInput] = useState("");
  const [runDateLoading, setRunDateLoading] = useState(false);
  const [runMissingLoading, setRunMissingLoading] = useState(false);
  const [pipelineDateInput, setPipelineDateInput] = useState(requestedDate ?? "");
  const [pipelineStartLoading, setPipelineStartLoading] = useState(false);
  const [pipelineStatus, setPipelineStatus] = useState<PipelineStatusPayload | null>(null);
  const [pipelineLogs, setPipelineLogs] = useState<PipelineLogsPayload | null>(null);
  const [pipelineLogsLoading, setPipelineLogsLoading] = useState(false);
  const [logSheetOpen, setLogSheetOpen] = useState(false);
  const [logTaskId, setLogTaskId] = useState<string | null>(null);
  const [actionMessage, setActionMessage] = useState<string | null>(null);
  const [chatMode, setChatMode] = useState<ChatMode>("contextual");
  const [chatMessages, setChatMessages] = useState<ChatMessage[]>([
    {
      role: "assistant",
      content: "已连接到新闻前端。你可以直接询问当天热点，也可以切换到通用聊天。",
    },
  ]);
  const [chatInput, setChatInput] = useState("");
  const [chatLoading, setChatLoading] = useState(false);
  const lastPipelineStateRef = useRef<string | null>(null);

  const availableDateSet = useMemo(() => new Set(daily?.available_dates ?? []), [daily?.available_dates]);
  const monthGrid = useMemo(() => createMonthGrid(displayMonth), [displayMonth]);
  const reportParagraphs = useMemo(() => clampParagraphs(daily?.report.markdown ?? ""), [daily?.report.markdown]);
  const reportTitle = useMemo(() => extractReportTitle(daily?.report.markdown ?? ""), [daily?.report.markdown]);
  const reportExcerpt = useMemo(() => extractReportExcerpt(daily?.report.markdown ?? ""), [daily?.report.markdown]);
  const displayedNewsItems = useMemo(
    () => (isAllView ? daily?.news_items ?? [] : (daily?.news_items ?? []).slice(0, 10)),
    [daily?.news_items, isAllView],
  );
  const focusedPipelineTask = useMemo(
    () => pipelineStatus?.active_task ?? pipelineStatus?.queued_tasks[0] ?? pipelineStatus?.last_task ?? null,
    [pipelineStatus],
  );
  const pipelineProgressValue = useMemo(() => {
    if (!focusedPipelineTask) {
      return 0;
    }
    if (focusedPipelineTask.status === "succeeded") {
      return 100;
    }
    return Math.round(Math.max(0, Math.min(1, focusedPipelineTask.progress)) * 100);
  }, [focusedPipelineTask]);
  const pipelinePollMs = focusedPipelineTask && ["queued", "running"].includes(focusedPipelineTask.status) ? 2000 : 12000;

  async function loadCoverage(targetDate?: string | null) {
    setCoverageLoading(true);
    try {
      const query = targetDate ? `?selected_date=${encodeURIComponent(targetDate)}` : "";
      const response = await fetch(`${API_BASE}/api/frontend/coverage${query}`);
      if (!response.ok) {
        throw new Error(`覆盖状态加载失败: ${response.status}`);
      }
      const payload = (await response.json()) as CoveragePayload;
      setCoverage(payload);
      if (payload.selected_date) {
        setRunDateInput(payload.selected_date);
      }
    } catch (loadError) {
      setError(loadError instanceof Error ? loadError.message : "覆盖状态加载失败");
    } finally {
      setCoverageLoading(false);
    }
  }

  async function loadDaily(date?: string | null) {
    setLoading(true);
    setError(null);
    try {
      const query = date ? `?date=${encodeURIComponent(date)}` : "";
      const response = await fetch(`${API_BASE}/api/frontend/daily${query}`);
      if (!response.ok) {
        throw new Error(`加载失败: ${response.status}`);
      }
      const payload = (await response.json()) as DailyPayload;
      setDaily(payload);
      setSelectedDate(payload.date);
      if (payload.date) {
        setDisplayMonth(new Date(payload.date));
        setRunDateInput(payload.date);
        setPipelineDateInput(payload.date);
      }
      await loadCoverage(payload.date);
    } catch (loadError) {
      setError(loadError instanceof Error ? loadError.message : "加载数据失败");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadDaily(contextDate);
  }, [contextDate]);

  useEffect(() => {
    if (!isArticleView || !requestedArticleCluster) {
      setSelectedArticle(null);
      setArticleLoading(false);
      return;
    }

    const clusterId = requestedArticleCluster;

    let disposed = false;

    async function loadRequestedArticle() {
      setArticleLoading(true);
      setSelectedArticle(null);
      try {
        const params = new URLSearchParams();
        params.set("cluster_id", clusterId);
        if (requestedArticleId) {
          params.set("article_id", requestedArticleId);
        }
        if (contextDate) {
          params.set("date", contextDate);
        }
        const response = await fetch(`${API_BASE}/api/frontend/article-detail?${params.toString()}`);
        if (!response.ok) {
          throw new Error(`正文加载失败: ${response.status}`);
        }
        const payload = (await response.json()) as ArticleDetail;
        if (!disposed) {
          setSelectedArticle(payload);
        }
      } catch (loadError) {
        if (!disposed) {
          setError(loadError instanceof Error ? loadError.message : "正文加载失败");
        }
      } finally {
        if (!disposed) {
          setArticleLoading(false);
        }
      }
    }

    void loadRequestedArticle();

    return () => {
      disposed = true;
    };
  }, [contextDate, isArticleView, requestedArticleCluster, requestedArticleId]);

  async function loadPipelineStatus(options?: { silent?: boolean }) {
    try {
      const response = await fetch(`${API_BASE}/admin/full-pipeline/tasks/status`);
      if (!response.ok) {
        throw new Error(`完整流水线状态加载失败: ${response.status}`);
      }
      setPipelineStatus((await response.json()) as PipelineStatusPayload);
    } catch (loadError) {
      if (!options?.silent) {
        setError(loadError instanceof Error ? loadError.message : "完整流水线状态加载失败");
      }
    }
  }

  async function loadPipelineLogs(targetTaskId?: string | null, options?: { silent?: boolean }) {
    const resolvedTaskId = targetTaskId ?? logTaskId ?? focusedPipelineTask?.task_id ?? null;
    if (!resolvedTaskId) {
      setPipelineLogs({ task: null, lines: [] });
      return;
    }

    if (!options?.silent) {
      setPipelineLogsLoading(true);
    }

    try {
      const response = await fetch(
        `${API_BASE}/admin/full-pipeline/tasks/logs?task_id=${encodeURIComponent(resolvedTaskId)}`,
      );
      if (!response.ok) {
        throw new Error(`终端输出加载失败: ${response.status}`);
      }
      setPipelineLogs((await response.json()) as PipelineLogsPayload);
    } catch (loadError) {
      if (!options?.silent) {
        setError(loadError instanceof Error ? loadError.message : "终端输出加载失败");
      }
    } finally {
      if (!options?.silent) {
        setPipelineLogsLoading(false);
      }
    }
  }

  useEffect(() => {
    let disposed = false;

    async function pollStatus() {
      if (disposed) {
        return;
      }
      await loadPipelineStatus({ silent: true });
    }

    void pollStatus();
    const timerId = window.setInterval(() => {
      void pollStatus();
    }, pipelinePollMs);

    return () => {
      disposed = true;
      window.clearInterval(timerId);
    };
  }, [pipelinePollMs]);

  useEffect(() => {
    const signature = focusedPipelineTask ? `${focusedPipelineTask.task_id}:${focusedPipelineTask.status}` : null;
    const previous = lastPipelineStateRef.current;
    lastPipelineStateRef.current = signature;

    if (!focusedPipelineTask || !previous) {
      return;
    }

    const [previousTaskId, previousStatus] = previous.split(":");
    if (previousTaskId !== focusedPipelineTask.task_id) {
      return;
    }
    if (!["queued", "running"].includes(previousStatus)) {
      return;
    }
    if (!["succeeded", "failed"].includes(focusedPipelineTask.status)) {
      return;
    }

    const refreshDate = focusedPipelineTask.requested_date ?? selectedDate ?? undefined;
    void loadDaily(refreshDate);
  }, [focusedPipelineTask, selectedDate]);

  useEffect(() => {
    if (!logSheetOpen) {
      return;
    }

    const resolvedTaskId = logTaskId ?? focusedPipelineTask?.task_id ?? null;
    if (!resolvedTaskId) {
      return;
    }

    let disposed = false;

    async function pollLogs() {
      if (disposed) {
        return;
      }
      await loadPipelineLogs(resolvedTaskId, { silent: true });
    }

    void pollLogs();
    const timerId = window.setInterval(() => {
      void pollLogs();
    }, 2500);

    return () => {
      disposed = true;
      window.clearInterval(timerId);
    };
  }, [logSheetOpen, logTaskId, focusedPipelineTask?.task_id]);

  async function createFullPipelineTask() {
    if (pipelineStartLoading) {
      return;
    }

    setPipelineStartLoading(true);
    setError(null);

    try {
      const response = await fetch(`${API_BASE}/admin/full-pipeline/tasks`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          date: pipelineDateInput || null,
          upload_cos: false,
          send_email: false,
        }),
      });
      const payload = (await response.json()) as CreatePipelineTaskResult | { detail?: unknown };
      if (!response.ok) {
        throw new Error(typeof payload === "object" ? JSON.stringify(payload) : `完整流水线提交失败: ${response.status}`);
      }
      const result = payload as CreatePipelineTaskResult;
      setActionMessage(result.message);
      setPipelineStatus((current) => ({
        active_task: result.task.status === "running" ? result.task : current?.active_task ?? null,
        queued_tasks:
          result.task.status === "queued"
            ? [...(current?.queued_tasks ?? []).filter((item) => item.task_id !== result.task.task_id), result.task]
            : current?.queued_tasks ?? [],
        last_task: current?.last_task ?? null,
        worker_busy: current?.worker_busy ?? false,
        queue_size: current?.queue_size ?? 0,
      }));
      await loadPipelineStatus();
    } catch (createError) {
      setError(createError instanceof Error ? createError.message : "完整流水线提交失败");
    } finally {
      setPipelineStartLoading(false);
    }
  }

  function openLogSheet(taskId?: string | null) {
    const resolvedTaskId = taskId ?? focusedPipelineTask?.task_id ?? null;
    if (!resolvedTaskId) {
      return;
    }
    setLogTaskId(resolvedTaskId);
    setLogSheetOpen(true);
    void loadPipelineLogs(resolvedTaskId);
  }

  async function runForDate() {
    if (!runDateInput || runDateLoading || runMissingLoading) {
      return;
    }

    setRunDateLoading(true);
    setError(null);
    setActionMessage(`正在生成 ${runDateInput} 的新闻...`);
    try {
      const response = await fetch(`${API_BASE}/admin/run-now?date=${encodeURIComponent(runDateInput)}`, {
        method: "POST",
      });
      const payload = (await response.json()) as RunResult | { detail?: unknown };
      if (!response.ok) {
        throw new Error(typeof payload === "object" ? JSON.stringify(payload) : `生成失败: ${response.status}`);
      }
      const result = payload as RunResult;
      setActionMessage(`已生成 ${result.report_date}，抓取 ${result.fetched} 条，输出 ${result.reported} 条。`);
      await loadDaily(result.report_date);
    } catch (runError) {
      setError(runError instanceof Error ? runError.message : "指定日期生成失败");
      setActionMessage(null);
    } finally {
      setRunDateLoading(false);
    }
  }

  async function runMissingDates() {
    if (runMissingLoading || runDateLoading) {
      return;
    }

    setRunMissingLoading(true);
    setError(null);
    setActionMessage("正在补算最近 10 天缺失日期...");
    try {
      const response = await fetch(`${API_BASE}/admin/run-missing?days=10`, {
        method: "POST",
      });
      const payload = (await response.json()) as RunMissingResult | { detail?: unknown };
      if (!response.ok) {
        throw new Error(typeof payload === "object" ? JSON.stringify(payload) : `补算失败: ${response.status}`);
      }
      const result = payload as RunMissingResult;
      const failedCount = result.failed_dates.length;
      const completedCount = result.completed_dates.length;
      setActionMessage(
        failedCount
          ? `补算完成 ${completedCount} 天，失败 ${failedCount} 天。`
          : completedCount
            ? `补算完成，共补齐 ${completedCount} 天。`
            : "最近 10 天没有缺失日期，无需补算。",
      );
      await loadDaily(result.latest_completed_date ?? result.latest_available_date ?? selectedDate);
    } catch (runError) {
      setError(runError instanceof Error ? runError.message : "补算失败");
      setActionMessage(null);
    } finally {
      setRunMissingLoading(false);
    }
  }

  async function handleChatSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const text = chatInput.trim();
    if (!text || chatLoading) {
      return;
    }

    const nextMessages: ChatMessage[] = [...chatMessages, { role: "user", content: text }];
    setChatMessages(nextMessages);
    setChatInput("");
    setChatLoading(true);

    const articleIds = selectedArticle?.article_id !== null && selectedArticle?.article_id !== undefined
      ? [selectedArticle.article_id]
      : [];

    try {
      const response = await fetch(`${API_BASE}/api/frontend/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          mode: chatMode,
          date: selectedDate,
          article_ids: articleIds,
          messages: nextMessages,
        }),
      });

      if (!response.ok) {
        const detail = await response.text();
        throw new Error(detail || `聊天失败: ${response.status}`);
      }
      const payload = (await response.json()) as { reply: string };
      setChatMessages((current) => [...current, { role: "assistant", content: payload.reply }]);
    } catch (chatError) {
      setChatMessages((current) => [
        ...current,
        {
          role: "assistant",
          content: chatError instanceof Error ? chatError.message : "聊天请求失败",
        },
      ]);
    } finally {
      setChatLoading(false);
    }
  }

  function shiftMonth(offset: number) {
    setDisplayMonth((current) => new Date(current.getFullYear(), current.getMonth() + offset, 1));
  }

  const readingTitle = isArticleView ? selectedArticle?.title ?? "加载中..." : reportTitle;
  const readingSourceLabel = isArticleView
    ? [selectedArticle?.source, selectedArticle?.category].filter((value) => shouldShowBadge(value)).join(" / ") || "正文详情"
    : daily?.report.label ?? daily?.report.source ?? "深度分析终稿";
  const reportStatus = daily?.report.status ?? "missing";
  const reportStatusText = reportStatus === "ready" ? "终稿已生成" : reportStatus === "pending" ? "终稿生成中" : "暂无终稿";
  const chatContextTitle = isArticleView ? selectedArticle?.title ?? "未选择" : isReportView ? reportTitle : selectedArticle?.title ?? "未选择";
  const centerMode = isArticleView ? "article" : isReportView ? "report" : "overview";
  const leadNewsItem = displayedNewsItems[0] ?? daily?.news_items[0] ?? null;
  const previewNewsItems = (daily?.news_items ?? []).slice(0, 4);

  return (
    <div className="app-shell">
      <div className="ambient ambient-a" />
      <div className="ambient ambient-b" />
      <header className="topbar">
        <div>
          <p className="eyebrow">News Hub Console</p>
          <h1>新闻日报与深度报告工作台</h1>
        </div>
        <div className="topbar-meta">
          <span>{formatDateLabel(selectedDate)}</span>
          <span>{daily?.run?.run_id ?? "等待加载"}</span>
        </div>
      </header>

      {error ? <div className="error-banner">{error}</div> : null}
      <main className="layout-grid">
        <aside className="panel side-panel">
          <section className="calendar-card">
            <div className="calendar-head">
              <div>
                <p className="section-kicker">日期切换</p>
                <h2>
                  {displayMonth.getFullYear()} / {String(displayMonth.getMonth() + 1).padStart(2, "0")}
                </h2>
              </div>
              <div className="calendar-nav">
                <button type="button" onClick={() => shiftMonth(-1)}>
                  上月
                </button>
                <button type="button" onClick={() => shiftMonth(1)}>
                  下月
                </button>
              </div>
            </div>

            <div className="run-card">
              <div className="run-card-head">
                <div>
                  <p className="section-kicker">生成控制</p>
                  <h3>补算与按日生成</h3>
                </div>
                <span className={`status-pill ${coverage?.has_gap ? "warn" : "ok"}`}>
                  {coverageLoading ? "检查中" : coverage?.has_gap ? `缺 ${coverage.missing_count} 天` : "近 10 天完整"}
                </span>
              </div>

              <p className="run-summary">
                {coverage?.has_gap
                  ? `最近 ${coverage.window_days} 天发现缺口，点击一键补算只会补跑缺失日期。`
                  : "最近 10 天数据完整，仍可手动选择某一天重新生成新闻。"}
              </p>

              {coverage?.missing_dates.length ? (
                <div className="date-pill-list">
                  {coverage.missing_dates.map((dateValue) => (
                    <span key={dateValue} className="date-pill missing">
                      {formatIsoLabel(dateValue)}
                    </span>
                  ))}
                </div>
              ) : null}

              <div className="run-form">
                <input
                  type="date"
                  value={runDateInput}
                  max={coverage?.anchor_date}
                  onChange={(event) => setRunDateInput(event.target.value)}
                />
                <button type="button" onClick={() => void runForDate()} disabled={!runDateInput || runDateLoading || runMissingLoading}>
                  {runDateLoading ? "生成中..." : "生成指定日期"}
                </button>
              </div>

              {coverage?.has_gap ? (
                <button
                  type="button"
                  className="secondary-action"
                  onClick={() => void runMissingDates()}
                  disabled={runMissingLoading || runDateLoading}
                >
                  {runMissingLoading ? "补算中..." : "一键补算近 10 天缺失日期"}
                </button>
              ) : null}

              {actionMessage ? <div className="action-note">{actionMessage}</div> : null}
            </div>

            <div className="run-card pipeline-card">
              <div className="run-card-head">
                <div>
                  <p className="section-kicker">完整链路</p>
                  <h3>完整后端流水线</h3>
                </div>
                <span className={`status-pill ${getPipelineStatusTone(focusedPipelineTask?.status)}`}>
                  {getPipelineStatusLabel(focusedPipelineTask?.status)}
                </span>
              </div>

              <p className="run-summary">{describePipelineTask(focusedPipelineTask, pipelineStatus?.queue_size ?? 0)}</p>

              <div className="pipeline-form">
                <input
                  type="date"
                  value={pipelineDateInput}
                  max={coverage?.anchor_date}
                  onChange={(event) => setPipelineDateInput(event.target.value)}
                />
                <button type="button" onClick={() => void createFullPipelineTask()} disabled={pipelineStartLoading}>
                  {pipelineStartLoading ? "提交中..." : pipelineStatus?.worker_busy ? "加入完整流水线队列" : "运行完整流水线"}
                </button>
              </div>

              <div className="pipeline-inline-actions">
                <button
                  type="button"
                  className="secondary-action"
                  onClick={() => openLogSheet()}
                  disabled={!focusedPipelineTask && !pipelineLogs?.task}
                >
                  查看美化终端输出
                </button>
                <span className="date-pill">
                  {pipelineDateInput ? `业务日 ${formatIsoLabel(pipelineDateInput)}` : "默认业务日"}
                </span>
              </div>

              {focusedPipelineTask ? (
                <div className="pipeline-progress-block">
                  <div className="pipeline-progress-head">
                    <div>
                      <strong>{focusedPipelineTask.current_stage_label ?? getPipelineStatusLabel(focusedPipelineTask.status)}</strong>
                      <span>
                        {focusedPipelineTask.stage_index} / {focusedPipelineTask.stage_total}
                      </span>
                    </div>
                    <span>{pipelineProgressValue}%</span>
                  </div>
                  <div className="pipeline-progress-bar">
                    <span style={{ width: `${pipelineProgressValue}%` }} />
                  </div>

                  <div className="pipeline-facts">
                    <span>排队 {formatTimestampLabel(focusedPipelineTask.enqueued_at)}</span>
                    <span>开始 {formatTimestampLabel(focusedPipelineTask.started_at)}</span>
                    <span>结束 {formatTimestampLabel(focusedPipelineTask.finished_at)}</span>
                    <span>输出 {focusedPipelineTask.log_count} 条</span>
                    {focusedPipelineTask.exit_code !== null ? <span>退出码 {focusedPipelineTask.exit_code}</span> : null}
                  </div>

                  {focusedPipelineTask.error ? <div className="pipeline-error-note">{focusedPipelineTask.error}</div> : null}
                </div>
              ) : null}

              {pipelineStatus?.queued_tasks.length ? (
                <div className="pipeline-queue-list">
                  {pipelineStatus.queued_tasks.map((task) => (
                    <span key={task.task_id} className="date-pill missing">
                      队列 #{task.queue_position ?? "-"} {task.requested_date ?? "默认业务日"}
                    </span>
                  ))}
                </div>
              ) : null}
            </div>

            <div className="calendar-weekday-row">
              {WEEK_LABELS.map((label) => (
                <span key={label}>{label}</span>
              ))}
            </div>
            <div className="calendar-grid">
              {monthGrid.map((dateValue) => {
                const iso = dateValue.toISOString().slice(0, 10);
                const inMonth = dateValue.getMonth() === displayMonth.getMonth();
                const enabled = availableDateSet.has(iso);
                const active = iso === selectedDate;

                return (
                  <button
                    key={iso}
                    type="button"
                    className={`day-cell ${inMonth ? "" : "muted"} ${enabled ? "enabled" : ""} ${active ? "active" : ""}`.trim()}
                    disabled={!enabled || loading}
                    onClick={() => void loadDaily(iso)}
                  >
                    <span>{dateValue.getDate()}</span>
                  </button>
                );
              })}
            </div>
          </section>

          <section className="image-card">
            <div className="section-head compact">
              <div>
                <p className="section-kicker">视觉输出</p>
                <h2>程序生成图片</h2>
              </div>
              <span>{daily?.images.length ?? 0} / 2</span>
            </div>
            <div className="image-stack">
              {(daily?.images ?? []).map((image) => (
                <figure key={image.name} className="image-frame">
                  <img src={`${API_BASE}${image.url}`} alt={image.name} />
                  <figcaption>{image.name}</figcaption>
                </figure>
              ))}
              {!daily?.images.length ? <div className="empty-block">该日期没有归档图片。</div> : null}
            </div>
          </section>
        </aside>

        <section className="panel center-panel">
          <div className="section-head">
            <div>
              <p className="section-kicker">中间主区</p>
              <h2>
                {centerMode === "article"
                  ? "新闻正文"
                  : centerMode === "report"
                    ? "深度报告全文"
                    : "新闻入口与报告入口"}
              </h2>
            </div>
            <div className="summary-stats">
              <span>{formatDateLabel(selectedDate)}</span>
              <span>{daily?.is_latest ? "当前最新" : "历史日期"}</span>
              <a href={buildBrowseHref(selectedDate, isAllView)}>回到总览</a>
            </div>
          </div>

          {centerMode === "overview" ? (
            <div className="center-overview">
              <section className="entry-grid">
                <a className="entry-card news-entry" href={`/?view=all${selectedDate ? `&date=${encodeURIComponent(selectedDate)}` : ""}`}>
                  <p className="section-kicker">入口一</p>
                  <h3>新闻入口</h3>
                  <p>进入新闻流后查看当天热点、全部观察和每条正文详情。</p>
                  <div className="entry-meta">
                    <span>{daily?.news_items.length ?? 0} 条新闻</span>
                    <span>{leadNewsItem ? formatTime(leadNewsItem.publish_time) : "等待数据"}</span>
                  </div>
                  {leadNewsItem ? <strong>{leadNewsItem.title}</strong> : <strong>点击进入新闻流</strong>}
                </a>

                <a className="entry-card report-entry" href={buildReportHref(selectedDate, isAllView)}>
                  <p className="section-kicker">入口二</p>
                  <h3>报告入口</h3>
                  <p>进入深度报告页后阅读完整分析，不在首页直接铺开长文。</p>
                  <div className="entry-meta">
                    <span>{daily?.report.label ?? "深度分析终稿"}</span>
                    <span>{reportStatusText}</span>
                  </div>
                  <strong>{reportTitle}</strong>
                </a>
              </section>

              <section className="preview-grid">
                <article className="preview-panel">
                  <div className="section-head compact">
                    <div>
                      <p className="section-kicker">新闻预览</p>
                      <h2>只看小预览</h2>
                    </div>
                    <a href={`/?view=all${selectedDate ? `&date=${encodeURIComponent(selectedDate)}` : ""}`}>查看更多</a>
                  </div>
                  {loading ? (
                    <div className="news-skeletons">
                      {Array.from({ length: 3 }, (_, index) => (
                        <div key={index} className="skeleton-card preview-skeleton" />
                      ))}
                    </div>
                  ) : previewNewsItems.length ? (
                    <div className="preview-list">
                      {previewNewsItems.map((item, index) => (
                        <a key={`${item.cluster_id}-${index}`} className="preview-card" href={buildArticleHref(item, selectedDate, isAllView)}>
                          <div className="preview-card-head">
                            <span>{String(index + 1).padStart(2, "0")}</span>
                            <span>{formatTime(item.publish_time)}</span>
                          </div>
                          <h3>{item.title}</h3>
                          <p>{item.summary || item.preview || "暂无摘要"}</p>
                        </a>
                      ))}
                    </div>
                  ) : (
                    <div className="empty-block">当前没有新闻预览。</div>
                  )}
                </article>

                <article className="preview-panel report-preview-panel">
                  <div className="section-head compact">
                    <div>
                      <p className="section-kicker">报告预览</p>
                      <h2>只看一小段</h2>
                    </div>
                    <a href={buildReportHref(selectedDate, isAllView)}>查看更多</a>
                  </div>
                  {reportStatus === "ready" && daily?.report.markdown ? (
                    <a className="feature-story compact-feature" href={buildReportHref(selectedDate, isAllView)}>
                      <div className="feature-story-meta">
                        <span>{daily?.report.label ?? "深度分析终稿"}</span>
                        <span>{reportStatusText}</span>
                      </div>
                      <h3>{reportTitle}</h3>
                      <p>{reportExcerpt}</p>
                      <strong>点进去看更多</strong>
                    </a>
                  ) : reportStatus === "pending" ? (
                    <div className="empty-block">当前业务日的深度分析终稿还在生成中。</div>
                  ) : (
                    <div className="empty-block">当前没有可展示的深度报告。</div>
                  )}
                </article>
              </section>
            </div>
          ) : (
            <section className="reading-shell embedded-reading-shell">
              <div className="section-head compact reading-head">
                <div>
                  <p className="section-kicker">{isArticleView ? "新闻正文" : "深度报告"}</p>
                  <h2>{readingTitle}</h2>
                </div>
                <a className="back-link" href={browseHref}>
                  返回总览
                </a>
              </div>

              <div className="reading-meta">
                <span>{readingSourceLabel}</span>
                <span>{formatDateLabel(contextDate ?? selectedDate)}</span>
                {isArticleView && selectedArticle?.publish_time ? <span>{formatTime(selectedArticle.publish_time)}</span> : null}
                {!isArticleView ? <span>{reportStatusText}</span> : null}
              </div>

              {isArticleView ? (
                articleLoading && !selectedArticle ? (
                  <div className="empty-block">正在加载正文...</div>
                ) : selectedArticle ? (
                  <article className="reading-article">
                    <p className="article-summary">{selectedArticle.summary || selectedArticle.body_preview}</p>
                    <div className="reading-body">
                      {(selectedArticle.body || "暂无正文").split(/\n+/).filter(Boolean).map((paragraph, index) => (
                        <p key={index}>{paragraph}</p>
                      ))}
                    </div>
                    {selectedArticle.source_url ? (
                      <a className="article-link" href={selectedArticle.source_url} target="_blank" rel="noreferrer">
                        查看原始来源
                      </a>
                    ) : null}
                  </article>
                ) : (
                  <div className="empty-block">当前没有可展示的正文。</div>
                )
              ) : reportStatus === "ready" && reportParagraphs.length ? (
                <article className="reading-article">
                  <p className="article-summary">{reportExcerpt}</p>
                  <div className="reading-body">
                    {reportParagraphs.map((paragraph, index) => (
                      <p key={index}>{paragraph}</p>
                    ))}
                  </div>
                </article>
              ) : reportStatus === "pending" ? (
                <div className="empty-block">深度分析终稿正在生成中，请稍后刷新查看。</div>
              ) : (
                <div className="empty-block">当前没有可展示的深度报告。</div>
              )}
            </section>
          )}
        </section>

        <aside className="panel chat-panel">
          <div className="section-head">
            <div>
              <p className="section-kicker">DeepSeek</p>
              <h2>对话侧栏</h2>
            </div>
            <div className="chat-tabs">
              <button
                type="button"
                className={chatMode === "contextual" ? "active" : ""}
                onClick={() => setChatMode("contextual")}
              >
                新闻感知
              </button>
              <button
                type="button"
                className={chatMode === "general" ? "active" : ""}
                onClick={() => setChatMode("general")}
              >
                通用聊天
              </button>
            </div>
          </div>

          <div className="chat-hint">
            <span>上下文日期</span>
            <strong>{selectedDate ?? "未加载"}</strong>
            <span>{isReportView ? "选中报告" : "选中正文"}</span>
            <strong>{chatContextTitle}</strong>
          </div>

          <div className="chat-log">
            {chatMessages.map((message, index) => (
              <article key={index} className={`chat-bubble ${message.role}`}>
                <span>{message.role === "assistant" ? "DS" : "你"}</span>
                <p>{message.content}</p>
              </article>
            ))}
            {chatLoading ? <div className="chat-loading">DeepSeek 正在整理回复...</div> : null}
          </div>

          <form className="chat-form" onSubmit={handleChatSubmit}>
            <textarea
              value={chatInput}
              onChange={(event) => setChatInput(event.target.value)}
              placeholder="输入你的问题，例如：今天最值得盯的三条新闻是什么？"
              rows={5}
            />
            <button type="submit" disabled={chatLoading || !chatInput.trim()}>
              发送问题
            </button>
          </form>
        </aside>
      </main>

      {logSheetOpen ? (
        <div className="article-sheet-backdrop" onClick={() => setLogSheetOpen(false)}>
          <section className="article-sheet log-sheet" onClick={(event) => event.stopPropagation()}>
            <div className="section-head">
              <div>
                <p className="section-kicker">任务输出</p>
                <h2>{pipelineLogs?.task?.task_id ?? logTaskId ?? "终端输出"}</h2>
              </div>
              <div className="log-sheet-actions">
                <span className={`status-pill ${getPipelineStatusTone(pipelineLogs?.task?.status)}`}>
                  {getPipelineStatusLabel(pipelineLogs?.task?.status)}
                </span>
                <button type="button" onClick={() => setLogSheetOpen(false)}>
                  关闭
                </button>
              </div>
            </div>

            <div className="log-meta-grid">
              <span>{pipelineLogs?.task?.current_stage_label ?? "等待阶段标记"}</span>
              <span>业务日 {pipelineLogs?.task?.requested_date ?? "默认"}</span>
              <span>输出 {pipelineLogs?.task?.log_count ?? 0} 条</span>
              <span>开始 {formatTimestampLabel(pipelineLogs?.task?.started_at ?? null)}</span>
            </div>

            {pipelineLogsLoading && !pipelineLogs?.lines.length ? <div className="empty-block">正在加载终端输出...</div> : null}

            <div className="log-list">
              {pipelineLogs?.lines.length ? (
                pipelineLogs.lines.map((line) => (
                  <article key={`${line.index}-${line.timestamp}`} className={`log-entry ${line.kind}`}>
                    <span className="log-index">{String(line.index).padStart(3, "0")}</span>
                    <div>
                      <span className="log-time">{formatTimestampLabel(line.timestamp)}</span>
                      <p>{line.text}</p>
                    </div>
                  </article>
                ))
              ) : pipelineLogsLoading ? null : (
                <div className="empty-block">当前没有可展示的终端输出。</div>
              )}
            </div>
          </section>
        </div>
      ) : null}
    </div>
  );
}