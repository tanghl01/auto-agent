import { useEffect, useState } from 'react';
import { FileBrowser } from './FileBrowser';
import { api } from '../api';
import type { ProjectStatus, ResearchRecordGroup } from '../types';
import { CancelledSubmissionIcon } from './CancelledSubmissionIcon';

interface Props {
  project: ProjectStatus;
  onClose: () => void;
}

function formatTimestamp(value: unknown): string {
  if (typeof value !== 'string' || !value) {
    return '未记录';
  }
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString();
}

function displayPaperTitle(value: string): string {
  return value.replace(/\\[()]/g, '');
}

function formatValue(value: unknown): string {
  if (value == null || value === '') {
    return '未记录';
  }
  if (typeof value === 'boolean') {
    return value ? '是' : '否';
  }
  if (typeof value === 'number') {
    return Number.isInteger(value) ? String(value) : value.toFixed(1);
  }
  return String(value);
}

function inventoryProjectPath(project: ProjectStatus, path: string): string | null {
  const prefix = `${project.path}/`;
  if (path.startsWith(prefix)) return path.slice(prefix.length);
  if (!path.startsWith('projects/') && !path.startsWith('paper/')) return path;
  return null;
}

function InventoryFile({ project, path }: { project: ProjectStatus; path: string }) {
  const relative = inventoryProjectPath(project, path);
  return relative ? (
    <a href={api.fileDownloadUrl(project.id, relative)} target="_blank" rel="noreferrer">{path}</a>
  ) : <code>{path}</code>;
}

const POST_SUBMISSION_STATUSES = new Set([
  'submitted',
  'under_review',
  'pending_editor_decision',
  'major_revision',
  'minor_revision',
  'rejected',
  'accepted',
  'published',
  'withdrawn',
]);

function hasSubmissionActivity(project: ProjectStatus): boolean {
  const tracking = project.paper_tracking;
  return POST_SUBMISSION_STATUSES.has(tracking.status)
    || Boolean(
      tracking.journal
      || tracking.submitted_at
      || tracking.manuscript_id
      || tracking.current_round
      || tracking.decision_at
      || tracking.rounds.length,
    );
}

function SubmissionRounds({ project }: { project: ProjectStatus }) {
  const rounds = project.paper_tracking.rounds;
  if (rounds.length === 0) {
    return (
      <div className="empty-state empty-state--compact">
        {hasSubmissionActivity(project) ? '已投稿，但尚未登记外审或返修轮次。' : '尚未发生投稿，因此没有外审或返修轮次。'}
      </div>
    );
  }
  return (
    <div className="stack-list">
      {rounds.map((round, index) => (
        <div className="subcard" key={`${round.round ?? index}-${round.received_at ?? ''}`}>
          <div className="card__header">
            <h4>第 {round.round ?? index + 1} 轮</h4>
            <span>{round.decision || '决定未记录'}</span>
          </div>
          <ul className="detail-list detail-list--compact">
            <li><span>收到意见</span><strong>{formatTimestamp(round.received_at)}</strong></li>
            <li><span>返修版本</span><strong>{formatValue(round.revision_version)}</strong></li>
            <li><span>返修人员</span><strong>{round.revised_by?.length ? round.revised_by.join('、') : '未记录'}</strong></li>
            <li><span>重新投稿</span><strong>{formatTimestamp(round.resubmitted_at)}</strong></li>
            <li><span>返修 PR</span><strong>{round.pull_request ? `#${round.pull_request}` : '未记录'}</strong></li>
            <li><span>返修提交</span><strong>{formatValue(round.revision_commit)}</strong></li>
            <li><span>返修期限</span><strong>{formatTimestamp(round.due_at)}</strong></li>
            <li><span>备注</span><strong>{formatValue(round.notes)}</strong></li>
          </ul>
          {(round.feedback_files?.length || round.response_file || round.changed_files?.length) && (
            <div className="submission-files">
              {round.feedback_files?.map((path) => (
                <div key={path}><span>审稿意见：</span><InventoryFile project={project} path={path} /></div>
              ))}
              {round.response_file && <div><span>回复文件：</span><InventoryFile project={project} path={round.response_file} /></div>}
              {round.changed_files?.map((file) => (
                <div key={file.path}>
                  <span>修改文件：</span><InventoryFile project={project} path={file.path} />
                  {file.summary ? ` · ${file.summary}` : ''}
                </div>
              ))}
            </div>
          )}
        </div>
      ))}
    </div>
  );
}

function ResearchRecordPanel({ project, title, group }: { project: ProjectStatus; title: string; group?: ResearchRecordGroup }) {
  if (!group || group.count === 0) {
    return (
      <div className="subcard evidence-panel">
        <div className="card__header"><h4>{title}</h4><span>0 项</span></div>
        <div className="empty-state empty-state--compact">尚未找到对应记录。</div>
      </div>
    );
  }
  return (
    <div className="subcard evidence-panel">
      <div className="card__header">
        <h4>{title}</h4>
        <span>{group.count} 项 · 最近 {formatTimestamp(group.latest_updated_at)}</span>
      </div>
      <div className="evidence-files">
        {group.files.slice(0, 10).map((file) => (
          <div key={`${file.repository}:${file.path}`}>
            <strong>{file.source_label}</strong>
            {file.repository === 'ara' ? (
              <InventoryFile project={project} path={file.path} />
            ) : (
              <code title={`${file.repository}:${file.path}`}>{file.repository}:{file.path}</code>
            )}
          </div>
        ))}
      </div>
      {(group.files_truncated || group.files.length > 10) && <p className="muted">这里只展示最近 10 项，完整计数保留在清单数据中。</p>}
    </div>
  );
}

export function ProjectModal({ project, onClose }: Props) {
  const [projectSnapshot, setProjectSnapshot] = useState<ProjectStatus>(project);
  const [loadError, setLoadError] = useState<string | null>(null);
  const pdfUrl = projectSnapshot.pdf_path ? api.pdfUrl(projectSnapshot.id, projectSnapshot.pdf_path) : null;

  useEffect(() => {
    setProjectSnapshot(project);
  }, [project]);

  useEffect(() => {
    let active = true;
    let intervalId: number | undefined;
    const load = async () => {
      try {
        const projectPayload = await api.getProject(project.id);
        if (active) {
          setProjectSnapshot(projectPayload);
          setLoadError(null);
        }
      } catch (error) {
        if (active) {
          setLoadError(String(error));
        }
      }
    };
    void load();
    intervalId = window.setInterval(() => {
      void load();
    }, 3000);
    return () => {
      active = false;
      if (intervalId !== undefined) {
        window.clearInterval(intervalId);
      }
    };
  }, [project.id]);

  const researchRecords = projectSnapshot.paper_tracking.research_records;
  const submitted = hasSubmissionActivity(projectSnapshot);

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal modal--wide" onClick={(e) => e.stopPropagation()}>
        <div className="modal__header">
          <div>
            <h2>{displayPaperTitle(projectSnapshot.paper_title)}</h2>
            <p><code>{projectSnapshot.paper_id}</code> · {projectSnapshot.name} · {projectSnapshot.path}</p>
          </div>
          <button onClick={onClose}>关闭</button>
        </div>
        <div className="modal__body">
          {loadError && <div className="error-banner">{loadError}</div>}

          <section className="panel-grid">
            <div className="card">
              <div className="card__header">
                <h3>论文档案</h3>
                <span>{projectSnapshot.paper_tracking.version || '版本未记录'}</span>
              </div>
              <ul className="detail-list">
                <li>
                  <span>作者</span>
                  <strong>{projectSnapshot.paper_tracking.author_people.length
                    ? projectSnapshot.paper_tracking.author_people.map((person) => person.display_name || person.name_zh || person.name).join('、')
                    : projectSnapshot.paper_tracking.authors.length ? projectSnapshot.paper_tracking.authors.join('、') : '未登记作者'}</strong>
                </li>
                <li><span>作者来源</span><strong>{projectSnapshot.paper_tracking.authors_defaulted ? '默认作者元数据 · ' : ''}<code>{projectSnapshot.paper_tracking.authors_source || '未找到'}</code></strong></li>
                {projectSnapshot.paper_tracking.author_affiliations.map((affiliation, index) => (
                  <li key={`${affiliation.id ?? 'affiliation'}-${index}`}>
                    <span>作者单位</span>
                    <strong>{affiliation.name_zh ? `${affiliation.name_zh}（${affiliation.name}）` : affiliation.name}</strong>
                  </li>
                ))}
                {projectSnapshot.paper_tracking.author_funding.map((funding, index) => (
                  <li key={`${funding.grant_number ?? 'funding'}-${index}`}><span>基金赞助</span><strong>{funding.statement}</strong></li>
                ))}
                <li><span>创建日期</span><strong>{formatTimestamp(projectSnapshot.paper_tracking.created_at)}</strong></li>
                <li><span>领域</span><strong>{projectSnapshot.paper_tracking.domain}/{projectSnapshot.paper_tracking.subdomain}</strong></li>
                <li><span>既有自评</span><strong>{projectSnapshot.paper_tracking.self_score == null ? '未记录' : `${projectSnapshot.paper_tracking.self_score} / ${projectSnapshot.paper_tracking.self_score_scale ?? 10}`}</strong></li>
                <li><span>支撑材料</span><strong>{projectSnapshot.paper_tracking.support_score == null ? '未记录' : `${projectSnapshot.paper_tracking.support_score}%`}</strong></li>
                <li><span>最后更新</span><strong>{formatTimestamp(projectSnapshot.last_updated)}</strong></li>
              </ul>
              <div className="inline-actions">
                {pdfUrl && <a href={pdfUrl} target="_blank" rel="noreferrer">打开 PDF</a>}
                {projectSnapshot.proposal_path && <a href={api.fileDownloadUrl(projectSnapshot.id, projectSnapshot.proposal_path)} target="_blank" rel="noreferrer">研究提案</a>}
                {projectSnapshot.blueprint_path && <a href={api.fileDownloadUrl(projectSnapshot.id, projectSnapshot.blueprint_path)} target="_blank" rel="noreferrer">论文蓝图</a>}
              </div>
            </div>

            <div className="card">
              <div className="card__header">
                <h3>支撑材料发布</h3>
                <span>{projectSnapshot.paper_tracking.support_publication.status_label || '未规划'}</span>
              </div>
              <ul className="detail-list">
                <li><span>发布方式</span><strong>{projectSnapshot.paper_tracking.support_publication.mode_label || '未规划'}</strong></li>
                <li><span>Zenodo 环境</span><strong>{projectSnapshot.paper_tracking.support_publication.mode === 'not_required' ? '不适用' : projectSnapshot.paper_tracking.support_publication.zenodo.environment === 'production' ? '正式站' : projectSnapshot.paper_tracking.support_publication.zenodo.environment === 'sandbox' ? 'Sandbox 测试站' : '未配置'}</strong></li>
                <li><span>材料版本</span><strong>{formatValue(projectSnapshot.paper_tracking.support_publication.zenodo.version)}</strong></li>
                <li>
                  <span>版本 DOI</span>
                  <strong>{projectSnapshot.paper_tracking.support_publication.zenodo.version_doi_url
                    ? <a href={projectSnapshot.paper_tracking.support_publication.zenodo.version_doi_url} target="_blank" rel="noreferrer">{projectSnapshot.paper_tracking.support_publication.zenodo.version_doi}</a>
                    : '尚未生成'}</strong>
                </li>
                <li>
                  <span>Concept DOI</span>
                  <strong>{projectSnapshot.paper_tracking.support_publication.zenodo.concept_doi_url
                    ? <a href={projectSnapshot.paper_tracking.support_publication.zenodo.concept_doi_url} target="_blank" rel="noreferrer">{projectSnapshot.paper_tracking.support_publication.zenodo.concept_doi}</a>
                    : '尚未生成'}</strong>
                </li>
                {projectSnapshot.paper_tracking.support_publication.zenodo.record_url && (
                  <li><span>Zenodo 记录</span><strong><a href={projectSnapshot.paper_tracking.support_publication.zenodo.record_url} target="_blank" rel="noreferrer">打开归档</a></strong></li>
                )}
                {projectSnapshot.paper_tracking.support_publication.github.repository_url && (
                  <li><span>GitHub 仓库</span><strong><a href={projectSnapshot.paper_tracking.support_publication.github.repository_url} target="_blank" rel="noreferrer">打开仓库</a></strong></li>
                )}
                {projectSnapshot.paper_tracking.support_publication.github.release_url && (
                  <li><span>GitHub 固定版本</span><strong><a href={projectSnapshot.paper_tracking.support_publication.github.release_url} target="_blank" rel="noreferrer">打开版本</a></strong></li>
                )}
              </ul>
              {projectSnapshot.paper_tracking.support_publication.mode === 'zenodo_only' && <p className="tracking-note">静态材料直接归档到 Zenodo，不要求另建 GitHub 仓库。</p>}
              {projectSnapshot.paper_tracking.support_publication.mode === 'github_zenodo' && <p className="tracking-note">GitHub 用于安装、维护和 Issue；论文正式引用 Zenodo 的具体版本 DOI。</p>}
              {projectSnapshot.paper_tracking.support_publication.zenodo.environment === 'sandbox' && projectSnapshot.paper_tracking.support_publication.status !== 'not_required' && <p className="tracking-note">当前只配置为 Sandbox；正式 DOI 发布前需切换 production 并显式确认。</p>}
            </div>

            <div className="card">
              <div className="card__header">
                <h3>投稿与返修管线</h3>
                {projectSnapshot.paper_tracking.status === 'abandoned' ? (
                  <span className="submission-cancel-summary"><CancelledSubmissionIcon />{projectSnapshot.paper_tracking.status_label}</span>
                ) : (
                  <span>{projectSnapshot.paper_tracking.status_label} · {projectSnapshot.paper_tracking.progress}%</span>
                )}
              </div>
              <ul className="detail-list">
                <li><span>目标期刊</span><strong>{projectSnapshot.paper_tracking.target_journal || '尚未确定（未找到确认记录）'}</strong></li>
                <li><span>投稿人</span><strong>{formatValue(projectSnapshot.paper_tracking.submitted_by)}</strong></li>
                <li><span>投稿人依据</span><strong>{projectSnapshot.paper_tracking.submitted_by_source === 'manual' ? '单篇人工登记' : projectSnapshot.paper_tracking.submitted_by_source === 'second_author' ? '二作默认负责投稿' : '作者或投稿人尚未确认'}</strong></li>
                {submitted && <li><span>实际投稿期刊</span><strong>{formatValue(projectSnapshot.paper_tracking.journal)}</strong></li>}
                {submitted && <li><span>投稿日期</span><strong>{formatTimestamp(projectSnapshot.paper_tracking.submitted_at)}</strong></li>}
                {submitted && <li><span>稿件编号</span><strong>{formatValue(projectSnapshot.paper_tracking.manuscript_id)}</strong></li>}
                {submitted && <li><span>当前轮次</span><strong>{formatValue(projectSnapshot.paper_tracking.current_round)}</strong></li>}
                {submitted && <li><span>最近决定</span><strong>{formatTimestamp(projectSnapshot.paper_tracking.decision_at)}</strong></li>}
                {projectSnapshot.paper_tracking.quality_gate_status && <li><span>LLM 质量门禁</span><strong>{projectSnapshot.paper_tracking.quality_gate_status === 'frozen' ? '冻结' : '已通过'}</strong></li>}
                {projectSnapshot.paper_tracking.quality_gate_score != null && <li><span>保留版本自评</span><strong>{projectSnapshot.paper_tracking.quality_gate_score} / 10</strong></li>}
                {projectSnapshot.paper_tracking.quality_gate_decision && <li><span>投稿建议</span><strong>{projectSnapshot.paper_tracking.quality_gate_decision}</strong></li>}
                {projectSnapshot.paper_tracking.quality_gate_revision_rounds != null && <li><span>自动返修轮数</span><strong>{projectSnapshot.paper_tracking.quality_gate_revision_rounds} / {projectSnapshot.paper_tracking.quality_gate_max_revision_rounds ?? 3}</strong></li>}
                {projectSnapshot.paper_tracking.screening_label && <li><span>投稿可行性复核</span><strong>{projectSnapshot.paper_tracking.screening_label}</strong></li>}
                {projectSnapshot.paper_tracking.screening_compute_class && <li><span>算力判断</span><strong>{projectSnapshot.paper_tracking.screening_compute_class === 'single_local_gpu' ? '本机单卡可完成' : projectSnapshot.paper_tracking.screening_compute_class === 'cpu_or_no_gpu' ? 'CPU 或无需 GPU' : '超出本机单卡预算'}</strong></li>}
                {projectSnapshot.paper_tracking.screening_rationale && <li><span>分类依据</span><strong>{projectSnapshot.paper_tracking.screening_rationale}</strong></li>}
                {projectSnapshot.paper_tracking.screening_open_data_basis && <li><span>开放数据 / 证据</span><strong>{projectSnapshot.paper_tracking.screening_open_data_basis}</strong></li>}
                {projectSnapshot.paper_tracking.screening_next_evidence && <li><span>下一步证据</span><strong>{projectSnapshot.paper_tracking.screening_next_evidence}</strong></li>}
                <li><span>外审档案</span><strong><code>{projectSnapshot.paper_tracking.review_file || '未配置'}</code></strong></li>
              </ul>
              {!submitted && (
                <p className="tracking-note">尚未发生实际投稿；期刊、投稿日期、稿件编号、审稿决定和外审轮次将在投稿后登记。</p>
              )}
              {!projectSnapshot.paper_tracking.tracked && (
                <p className="tracking-note">请在 <code>paper_inventory/config.json</code> 中建立投稿记录。</p>
              )}
              {projectSnapshot.paper_tracking.terminal_outcome === 'accepted' && <p className="tracking-note tracking-note--done">论文已投中，投稿流程结束。</p>}
              {projectSnapshot.paper_tracking.terminal_outcome === 'abandoned' && <p className="tracking-note tracking-note--abandoned">投稿已取消；论文、实验和评审记录继续保留为内部档案。</p>}
            </div>
          </section>

          <section className="card">
            <div className="card__header">
              <h3>研究过程记录</h3>
              <span>{researchRecords.source_roots?.length ?? 0} 个证据来源</span>
            </div>
            <div className="evidence-grid">
              <ResearchRecordPanel project={projectSnapshot} title="论文生成记录" group={researchRecords.generation} />
              <ResearchRecordPanel project={projectSnapshot} title="实验 / 证明记录" group={researchRecords.experiments} />
              <ResearchRecordPanel project={projectSnapshot} title="内部返修记录" group={researchRecords.internal_revisions} />
            </div>
            {researchRecords.source_roots?.length ? (
              <details className="evidence-sources">
                <summary>查看全部证据来源目录</summary>
                <ul className="detail-list">
                  {researchRecords.source_roots.map((source, index) => (
                    <li key={`${source.repository}:${source.path}:${index}`}>
                      <span>{source.label}</span>
                      <strong><code>{source.repository}:{source.path}</code> · {source.matched_files} 个匹配文件</strong>
                    </li>
                  ))}
                </ul>
              </details>
            ) : null}
          </section>

          <section className="card">
            <div className="card__header">
              <h3>论文名称与变更历史</h3>
              <span>{projectSnapshot.paper_tracking.title_history.length} 次历史变更</span>
            </div>
            <ul className="detail-list">
              <li><span>当前论文全名</span><strong>{displayPaperTitle(projectSnapshot.paper_title)}</strong></li>
            </ul>
            {projectSnapshot.paper_tracking.title_history.length === 0 ? (
              <div className="empty-state empty-state--compact">当前名称是注册基线，尚无名称变更。</div>
            ) : (
              <div className="timeline timeline--compact">
                {projectSnapshot.paper_tracking.title_history.map((entry, index) => (
                  <div className="timeline__item" key={`${entry.title}-${index}`}>
                    <div className="timeline__meta">
                      <strong>{displayPaperTitle(entry.title)}</strong>
                      <span>{formatTimestamp(entry.changed_at || entry.valid_to || entry.valid_from)}</span>
                    </div>
                    {entry.reason && <p>{entry.reason}</p>}
                  </div>
                ))}
              </div>
            )}
          </section>

          <section className="card">
            <div className="card__header">
              <h3>外审与返修轮次</h3>
              <span>{projectSnapshot.paper_tracking.rounds.length} 轮</span>
            </div>
            <SubmissionRounds project={projectSnapshot} />
          </section>

          <section className="card">
            <h3>项目文件</h3>
            <FileBrowser project={projectSnapshot} />
          </section>
        </div>
      </div>
    </div>
  );
}
