import type { TaskStatus } from '../types';
import { stageLabels, taskStatusLabels } from '../labels';

interface Props {
  tasks: TaskStatus[];
}

export function TaskPanel({ tasks }: Props) {
  if (tasks.length === 0) {
    return <div className="card empty-state">当前没有正在跟踪的实时任务。</div>;
  }
  return (
    <div className="task-list">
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
          <pre className="log-box">{task.logs.slice(-12).map((entry) => `[${entry.timestamp}] ${entry.message}`).join('\n')}</pre>
        </div>
      ))}
    </div>
  );
}
