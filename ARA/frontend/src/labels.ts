import type { StageName, TaskStatus } from './types';

export const stageLabels: Record<StageName, string> = {
  ideation: '选题构思',
  planning: '研究规划',
  experiment: '实验执行',
  analysis_report: '分析报告',
  writing: '论文撰写',
  revision: '内部返修',
  submission: '投稿材料生成',
  completed: '论文已生成',
  unknown: '尚未启动',
};

export const taskStatusLabels: Record<TaskStatus['status'], string> = {
  queued: '排队中',
  interrupted: '已中断',
  running: '运行中',
  completed: '已完成',
  failed: '失败',
  error: '错误',
};

export function formatDateTime(value?: string | null): string {
  if (!value) return '未记录';
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString('zh-CN');
}

export function formatValue(value: unknown): string {
  if (value == null || value === '') return '未记录';
  if (typeof value === 'boolean') return value ? '是' : '否';
  if (typeof value === 'number') return Number.isInteger(value) ? String(value) : value.toFixed(1);
  return String(value);
}
