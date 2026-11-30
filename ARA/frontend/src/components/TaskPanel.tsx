import { useState } from 'react';
import { api } from '../api';
import type { TaskStatus } from '../types';
import { stageLabels, taskStatusLabels } from '../labels';

interface Props {
  tasks: TaskStatus[];
}

export function TaskPanel({ tasks }: Props) {
  const [pending, setPending] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  async function resume(taskId: string) {
    setPending(taskId);
    setError(null);
    try {
      await api.resumeTask(taskId);
    } catch (err) {
      setError(String(err));
    } finally {
      setPending(null);
    }
  }

  if (tasks.length === 0) {
    return <div className="card empty-state">当前没有正在跟踪的实时任务。</div>;
  }
  return (
    <div className="task-list">
      {error && <p role="alert">{error}</p>}
      {tasks.map((task) => (
        <div className="card" key={task.task_id}>
          <div className="project-card__header">
            <div>
              <h3>{task.project_name}</h3>
              <p>{task.topic}</p>
            </div>
            <span className={`badge badge--${task.status === 'completed' ? 'done' : task.status === 'running' ? 'active' : 'error'}`}>{taskStatusLabels[task.status]}</span>
          </div>
          <div className="progress-row">
            <span>{stageLabels[task.current_stage]}</span>
            <strong>{task.progress}%</strong>
          </div>
          <div className="progress-bar"><span style={{ width: `${task.progress}%` }} /></div>
          {task.error && <p>{task.error}</p>}
          {['interrupted', 'failed'].includes(task.status) && (
            <button className="button" disabled={pending !== null} onClick={() => void resume(task.task_id)}>
              {pending === task.task_id ? '正在恢复…' : '从保存的阶段恢复'}
            </button>
          )}
          <pre className="log-box">{task.logs.slice(-12).map((entry) => `[${entry.timestamp}] ${entry.message}`).join('\n')}</pre>
        </div>
      ))}
    </div>
  );
}
