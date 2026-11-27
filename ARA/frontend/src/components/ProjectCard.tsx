import type { ProjectStatus } from '../types';
import { formatDateTime } from '../labels';
import { CancelledSubmissionIcon } from './CancelledSubmissionIcon';

interface Props {
  project: ProjectStatus;
  onOpen: (project: ProjectStatus) => void;
}

const scoreLabel = (value?: number) => (typeof value === 'number' ? value.toFixed(1) : 'N/A');

function submissionBadgeClass(status: ProjectStatus['paper_tracking']['status']): string {
  if (['accepted', 'published'].includes(status)) return 'done';
  if (status === 'abandoned') return 'abandoned';
  if (['major_revision', 'minor_revision'].includes(status)) return 'warning';
  if (['rejected', 'withdrawn'].includes(status)) return 'error';
  if (['untracked', 'unverified', 'drafting', 'on_hold'].includes(status)) return 'muted';
  return 'active';
}

export function ProjectCard({ project, onOpen }: Props) {
  const revision = project.revision;
  const tracking = project.paper_tracking;
  const score = tracking.self_score ?? revision?.final_score;
  const venue = tracking.journal || tracking.target_journal;
  const paperTitle = project.paper_title.replace(/\\[()]/g, '');
  const authorNames = tracking.author_people.length > 0
    ? tracking.author_people.map((person) => person.name_zh || person.name)
    : tracking.authors;
  const authors = authorNames.length > 0 ? authorNames.join('、') : '未登记作者';
  const isAbandoned = tracking.status === 'abandoned';
  const publication = tracking.support_publication;
  return (
    <button className={`project-row${isAbandoned ? ' project-row--abandoned' : ''}`} onClick={() => onOpen(project)}>
      <div className="project-row__identity">
        <div>
          <span className="paper-id">{project.paper_id}</span>
          <h3 title={paperTitle}>{paperTitle}</h3>
          <p title={`${project.name} · ${project.path}`}>{project.name} · {project.path}</p>
        </div>
        <div className="project-row__facts">
          <span>自评 {scoreLabel(score ?? undefined)}</span>
          <span>材料 {tracking.support_score == null ? 'N/A' : `${tracking.support_score}%`}</span>
          <span>归档 {publication.status_label || '未规划'}</span>
          <span>版本 {tracking.version || '未记录'}</span>
        </div>
      </div>

      <div className="project-row__people">
        <strong title={authors}>{authors}</strong>
        <span>
          {tracking.authors_status === 'manual'
            ? '人工登记作者'
            : tracking.authors_defaulted
              ? '未来论文默认作者元数据'
              : tracking.authors_status === 'declared'
                ? '读取自主稿'
                : '主稿作者未知'}
        </span>
      </div>

      <div className="project-row__people">
        <strong>{tracking.submitted_by || '未记录'}</strong>
        <span>{tracking.submitted_by_source === 'manual'
          ? '人工登记投稿人'
          : tracking.submitted_by_source === 'second_author' ? '二作（默认投稿人）' : '投稿人未知'}</span>
      </div>

      <div className={`pipeline-block pipeline-block--submission${isAbandoned ? ' pipeline-block--abandoned' : ''}`}>
        <div className="pipeline-block__header">
          <span className={`badge badge--${submissionBadgeClass(tracking.status)}`}>{tracking.status_label}</span>
          {isAbandoned ? <CancelledSubmissionIcon /> : <strong>{tracking.progress}%</strong>}
        </div>
        {!isAbandoned && <div className="progress-bar progress-bar--submission"><span style={{ width: `${tracking.progress}%` }} /></div>}
        <p>
          {tracking.terminal_outcome === 'accepted'
            ? `${venue || '期刊未记录'} · 投稿成功，流程结束`
            : tracking.terminal_outcome === 'abandoned'
              ? '投稿已取消 · 论文和研究记录仅作内部归档'
              : tracking.status === 'on_hold'
                ? tracking.screening_disposition === 'retain_candidate'
                  ? `待补证据 · ${tracking.screening_compute_class === 'single_local_gpu' ? '本机单卡可完成' : '无需大量显卡算力'}`
                  : tracking.quality_gate_status === 'frozen'
                  ? `冻结 · ${tracking.quality_gate_revision_rounds ?? 3} 轮返修后仍未达标`
                  : '暂停投稿 · 等待补充核心证据后重新评估'
              : tracking.tracked
                ? `${venue || '期刊未记录'}${tracking.current_round ? ` · 第 ${tracking.current_round} 轮` : ''}`
                : '请在 paper_inventory/config.json 中建立投稿记录'}
        </p>
      </div>

      <div className="project-row__action">
        <span>查看详情</span>
        <strong>→</strong>
        <small>{formatDateTime(project.last_updated)}</small>
      </div>
    </button>
  );
}
