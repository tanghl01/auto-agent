import { useEffect, useMemo, useState } from 'react';
import { api, WS_BASE } from '../api';
import type { PipelineStageName, TaskStatus } from '../types';
import { stageLabels, taskStatusLabels } from '../labels';

interface Props {
  onClose: () => void;
  onStarted: (taskId: string) => void;
}

export function RunProjectModal({ onClose, onStarted }: Props) {
  const stageOrder: PipelineStageName[] = [
    'ideation',
    'planning',
    'experiment',
    'analysis_report',
    'writing',
    'revision',
    'submission',
  ];
  const [topic, setTopic] = useState('');
  const [projectName, setProjectName] = useState('');
  const [startFrom, setStartFrom] = useState<PipelineStageName>('ideation');
  const [stopAfter, setStopAfter] = useState<'' | PipelineStageName>('');
  const [loading, setLoading] = useState(false);
  const [task, setTask] = useState<TaskStatus | null>(null);
  const [taskId, setTaskId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const wsUrl = useMemo(() => (taskId ? `${WS_BASE}/ws/tasks/${taskId}` : ''), [taskId]);
  const validationError = useMemo(() => {
    if (!topic.trim()) {
      return '研究主题不能为空。';
    }
    if (startFrom !== 'ideation' && !projectName.trim()) {
      return '从中间阶段继续运行时，必须填写已有项目名称。';
    }
    if (stopAfter && stageOrder.indexOf(stopAfter) < stageOrder.indexOf(startFrom)) {
      return '结束阶段不能早于起始阶段。';
    }
    return null;
  }, [projectName, startFrom, stopAfter, topic]);

  useEffect(() => {
    if (!wsUrl) return;
    const ws = new WebSocket(wsUrl);
    ws.onmessage = (event) => {
      const data = JSON.parse(event.data) as TaskStatus;
      setTask(data);
    };
    return () => ws.close();
  }, [wsUrl]);

  const submit = async () => {
    if (validationError) {
      setError(validationError);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const res = await api.runProject({
        topic,
        project_name: projectName || undefined,
        start_from: startFrom,
        stop_after: stopAfter || undefined,
      });
      setTaskId(res.task_id);
      onStarted(res.task_id);
      const current = await api.getTask(res.task_id);
      setTask(current);
    } catch (err) {
      setError(err instanceof Error ? err.message : '启动管线失败。');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal" onClick={(e) => e.stopPropagation()}>
        <div className="modal__header">
          <div>
            <h2>启动新项目</h2>
            <p>运行当前 ARA 论文生成管线，并实时查看阶段和日志。</p>
          </div>
          <button onClick={onClose}>关闭</button>
        </div>
        <div className="modal__body">
          {!taskId && (
            <div className="form-grid">
              <label>
                <span>研究主题</span>
                <textarea value={topic} onChange={(e) => setTopic(e.target.value)} rows={5} placeholder="请输入研究主题" />
              </label>
              <label>
                <span>项目名称</span>
                <input value={projectName} onChange={(e) => setProjectName(e.target.value)} placeholder="可选；名称保持英文" />
              </label>
              <label>
                <span>运行到</span>
                <select value={stopAfter} onChange={(e) => setStopAfter(e.target.value as typeof stopAfter)}>
                  <option value="">完整论文生成管线</option>
                  {stageOrder.map((stage) => (
                    <option key={stage} value={stage}>{stageLabels[stage]}</option>
                  ))}
                </select>
              </label>
              <label>
                <span>起始阶段</span>
                <select value={startFrom} onChange={(e) => setStartFrom(e.target.value as typeof startFrom)}>
                  {stageOrder.map((stage) => (
                    <option key={stage} value={stage}>{stageLabels[stage]}</option>
                  ))}
                </select>
              </label>
              {startFrom !== 'ideation' && (
                <p className="muted">继续运行会复用已有项目目录；目录不存在时请求会被拒绝。</p>
              )}
              {error && <p className="form-error">{error}</p>}
              <div className="inline-actions">
                <button className="primary" disabled={!!validationError || loading} onClick={submit}>{loading ? '正在启动…' : '启动论文生成管线'}</button>
              </div>
            </div>
          )}
          {task && (
            <div className="card">
              <div className="project-card__header">
                <div>
                  <h3>{task.project_name}</h3>
                  <p>{task.topic}</p>
                </div>
                <span className={`badge badge--${task.status === 'completed' ? 'done' : task.status === 'running' ? 'active' : 'error'}`}>{taskStatusLabels[task.status]}</span>
              </div>
              <div className="progress-row"><span>{stageLabels[task.current_stage]}</span><strong>{task.progress}%</strong></div>
              <div className="progress-bar"><span style={{ width: `${task.progress}%` }} /></div>
              <pre className="log-box">{task.logs.map((entry) => `[${entry.timestamp}] ${entry.message}`).join('\n')}</pre>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
