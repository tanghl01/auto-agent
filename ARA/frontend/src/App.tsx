import { useEffect, useMemo, useState } from 'react';
import { api, WS_BASE } from './api';
import { ProjectCard } from './components/ProjectCard';
import { ProjectModal } from './components/ProjectModal';
import { RunProjectModal } from './components/RunProjectModal';
import { TaskPanel } from './components/TaskPanel';
import type { DashboardStatus, ProjectStatus, SubmissionStatus, SupportPublicationStatus, TaskStatus, WsPayload } from './types';

type SubmissionGroup = 'not_active' | 'active' | 'abandoned';

const activeSubmissionStatuses = new Set<SubmissionStatus>([
  'submitted',
  'under_review',
  'pending_editor_decision',
  'major_revision',
  'minor_revision',
]);

const submissionGroupByStatus: Record<SubmissionStatus, SubmissionGroup> = {
  untracked: 'not_active',
  unverified: 'not_active',
  drafting: 'not_active',
  ready_to_submit: 'not_active',
  submitted: 'active',
  under_review: 'active',
  pending_editor_decision: 'active',
  major_revision: 'active',
  minor_revision: 'active',
  rejected: 'not_active',
  accepted: 'active',
  published: 'active',
  on_hold: 'not_active',
  withdrawn: 'not_active',
  abandoned: 'abandoned',
};

const submissionGroups: Array<{ value: SubmissionGroup; label: string }> = [
  { value: 'not_active', label: '待投稿 / 待改投' },
  { value: 'active', label: '已投稿 / 审稿中' },
  { value: 'abandoned', label: '放弃投稿' },
];

const submissionStatusOptions: Array<{ value: SubmissionStatus; label: string }> = [
  { value: 'untracked', label: '未建立投稿台账' },
  { value: 'unverified', label: '投稿状态待核实' },
  { value: 'drafting', label: '尚未投稿' },
  { value: 'ready_to_submit', label: '可投稿' },
  { value: 'submitted', label: '已投稿' },
  { value: 'under_review', label: '审稿中' },
  { value: 'pending_editor_decision', label: '等待编辑决定' },
  { value: 'major_revision', label: '大修' },
  { value: 'minor_revision', label: '小修' },
  { value: 'rejected', label: '已拒稿，待改投' },
  { value: 'accepted', label: '已接收' },
  { value: 'published', label: '已发表' },
  { value: 'on_hold', label: '保留投稿机会 / 暂停' },
  { value: 'withdrawn', label: '已撤稿' },
  { value: 'abandoned', label: '放弃投稿' },
];

export default function App() {
  const [projects, setProjects] = useState<ProjectStatus[]>([]);
  const [status, setStatus] = useState<DashboardStatus | null>(null);
  const [tasks, setTasks] = useState<TaskStatus[]>([]);
  const [selectedProject, setSelectedProject] = useState<ProjectStatus | null>(null);
  const [showRunModal, setShowRunModal] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState('');
  const [submissionGroup, setSubmissionGroup] = useState<SubmissionGroup>('not_active');
  const [submissionFilter, setSubmissionFilter] = useState('');
  const [supportFilter, setSupportFilter] = useState<SupportPublicationStatus | ''>('');
  const wsUrl = useMemo(() => `${WS_BASE}/ws`, []);

  useEffect(() => {
    const load = async () => {
      try {
        const [projectRes, statusRes, tasksRes] = await Promise.all([api.getProjects(), api.getStatus(), api.getTasks()]);
        setProjects(projectRes.projects);
        setStatus(statusRes);
        setTasks(tasksRes.tasks);
      } catch (err) {
        setError(String(err));
      }
    };
    load();
  }, []);

  useEffect(() => {
    let ws: WebSocket | undefined;
    let retry: ReturnType<typeof setTimeout> | undefined;
    let disposed = false;
    const connect = () => {
      ws = new WebSocket(wsUrl);
      ws.onopen = () => setError(null);
      ws.onmessage = (event) => {
        const data = JSON.parse(event.data) as WsPayload;
        setProjects(data.projects);
        setStatus({
          timestamp: data.timestamp,
          projects: {
            total: data.projects.length,
            active: data.projects.filter((project) => !['completed', 'unknown'].includes(project.current_stage)).length,
            completed: data.projects.filter((project) => project.current_stage === 'completed').length,
          },
          resources: data.resources,
        });
        setTasks(Object.values(data.tasks));
      };
      ws.onerror = () => setError('实时连接已断开，正在重新连接。');
      ws.onclose = () => {
        if (!disposed) retry = setTimeout(connect, 1500);
      };
    };
    connect();
    return () => {
      disposed = true;
      clearTimeout(retry);
      ws?.close();
    };
  }, [wsUrl]);

  const portfolio = useMemo(() => ({
    activeSubmissions: projects.filter((project) => activeSubmissionStatuses.has(project.paper_tracking.status)).length,
    // screening_disposition is a historical viability decision and can remain set
    // after a paper enters submission. Count the current, mutually exclusive status.
    retainedCandidates: projects.filter((project) => project.paper_tracking.status === 'on_hold').length,
    readyToSubmit: projects.filter((project) => project.paper_tracking.status === 'ready_to_submit').length,
    abandoned: projects.filter((project) => project.paper_tracking.status === 'abandoned').length,
    zenodoArchived: projects.filter((project) => project.paper_tracking.support_publication.status === 'published').length,
  }), [projects]);

  const submissionGroupCounts = useMemo(() => projects.reduce<Record<SubmissionGroup, number>>((counts, project) => {
    counts[submissionGroupByStatus[project.paper_tracking.status]] += 1;
    return counts;
  }, { not_active: 0, active: 0, abandoned: 0 }), [projects]);

  const visibleSubmissionStatusOptions = useMemo(
    () => submissionStatusOptions.filter((option) => submissionGroupByStatus[option.value] === submissionGroup),
    [submissionGroup],
  );

  const filteredProjects = useMemo(() => {
    const needle = search.trim().toLocaleLowerCase('zh-CN');
    return projects.filter((project) => {
      const tracking = project.paper_tracking;
      const publication = tracking.support_publication;
      const haystack = [project.paper_id, project.name, project.path, tracking.paper_title, ...tracking.authors, tracking.submitted_by, tracking.target_journal, tracking.journal, tracking.screening_rationale, tracking.screening_open_data_basis, tracking.screening_next_evidence, publication.zenodo.version_doi, publication.zenodo.concept_doi, publication.github.repository_url]
        .filter(Boolean)
        .join(' ')
        .toLocaleLowerCase('zh-CN');
      return submissionGroupByStatus[tracking.status] === submissionGroup
        && (!needle || haystack.includes(needle))
        && (!submissionFilter || tracking.status === submissionFilter)
        && (!supportFilter || publication.status === supportFilter);
    }).sort((left, right) => {
      const leftAbandoned = left.paper_tracking.status === 'abandoned';
      const rightAbandoned = right.paper_tracking.status === 'abandoned';
      if (leftAbandoned !== rightAbandoned) return leftAbandoned ? 1 : -1;
      const leftTime = Date.parse(left.paper_tracking.status_updated_at || left.last_updated || '') || 0;
      const rightTime = Date.parse(right.paper_tracking.status_updated_at || right.last_updated || '') || 0;
      return rightTime - leftTime;
    });
  }, [projects, search, submissionFilter, submissionGroup, supportFilter]);

  return (
    <div className="app-shell">
      <header className="hero">
        <div>
          <p className="eyebrow">ARA · 科研运营</p>
          <h1>研究项目与论文投稿台账</h1>
          <p className="hero__text">统一查看论文作者、投稿负责人、实际投稿、外审返修与研究过程证据。项目名称、文件名和仓库路径保持原始英文。</p>
        </div>
        <div className="hero__actions">
          <button className="primary" onClick={() => setShowRunModal(true)}>启动新项目</button>
        </div>
      </header>

      {error && <div className="error-banner">{error}</div>}

      <section className="stats-grid">
        <div className="card"><span>正式论文总数</span><strong>{status?.projects.total ?? projects.length}</strong></div>
        <div className="card"><span>保留投稿机会</span><strong>{portfolio.retainedCandidates}</strong></div>
        <div className="card"><span>当前可投稿</span><strong>{portfolio.readyToSubmit}</strong></div>
        <div className="card"><span>投稿处理中</span><strong>{portfolio.activeSubmissions}</strong></div>
        <div className="card"><span>其中 Zenodo 已归档</span><strong>{portfolio.zenodoArchived}</strong></div>
        <div className="card"><span>已放弃</span><strong>{portfolio.abandoned}</strong></div>
      </section>

      <div className="runtime-strip">
        <span>系统资源</span>
        <span>CPU {status?.resources.cpu.usage ?? 0}%</span>
        <span>内存 {status?.resources.memory.usage ?? 0}%</span>
        <span>GPU {status?.resources.gpu.usage == null ? '不可用' : `${status.resources.gpu.usage}%`}</span>
      </div>

      <section>
        <div className="section-header">
          <h2>实时任务</h2>
          <span>{tasks.length} 个任务</span>
        </div>
        <TaskPanel tasks={tasks} />
      </section>

      <section>
        <div className="section-header">
          <h2>正式论文列表</h2>
          <span>显示 {filteredProjects.length} / {submissionGroupCounts[submissionGroup]} 篇，本台账共 {projects.length} 篇</span>
        </div>
        <div className="submission-group-tabs" aria-label="正式论文投稿分组">
          {submissionGroups.map((group) => (
            <button
              key={group.value}
              type="button"
              className={`submission-group-tab${submissionGroup === group.value ? ' is-active' : ''}${group.value === 'abandoned' ? ' submission-group-tab--abandoned' : ''}`}
              aria-pressed={submissionGroup === group.value}
              onClick={() => {
                setSubmissionGroup(group.value);
                setSubmissionFilter('');
              }}
            >
              <span>{group.label}</span>
              <strong>{submissionGroupCounts[group.value]}</strong>
            </button>
          ))}
        </div>
        <div className="project-toolbar">
          <input
            type="search"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="搜索论文全名、作者、投稿人、项目名、路径或期刊"
          />
          <select value={submissionFilter} onChange={(event) => setSubmissionFilter(event.target.value)}>
            <option value="">本栏全部投稿状态</option>
            {visibleSubmissionStatusOptions.map((option) => (
              <option key={option.value} value={option.value}>{option.label}</option>
            ))}
          </select>
          <select value={supportFilter} onChange={(event) => setSupportFilter(event.target.value as SupportPublicationStatus | '')}>
            <option value="">全部支撑材料归档状态</option>
            <option value="planned">待整理</option>
            <option value="prepared">材料包已准备</option>
            <option value="draft">Zenodo 草稿</option>
            <option value="published">Zenodo 已归档</option>
            <option value="update_required">归档待更新</option>
            <option value="not_required">无需归档</option>
          </select>
        </div>
        <div className="project-list">
          <div className="project-list__heading" aria-hidden="true">
            <span>论文 / 项目</span>
            <span>作者</span>
            <span>投稿人</span>
            <span>投稿与返修管线</span>
            <span>操作</span>
          </div>
          {filteredProjects.map((project) => <ProjectCard key={project.id} project={project} onOpen={setSelectedProject} />)}
          {filteredProjects.length === 0 && <div className="card empty-state">没有符合筛选条件的项目。</div>}
        </div>
      </section>

      {selectedProject && <ProjectModal project={selectedProject} onClose={() => setSelectedProject(null)} />}
      {showRunModal && <RunProjectModal onClose={() => setShowRunModal(false)} onStarted={() => {}} />}
    </div>
  );
}
