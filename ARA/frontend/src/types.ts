export type StageName =
  | 'ideation'
  | 'planning'
  | 'experiment'
  | 'analysis_report'
  | 'writing'
  | 'revision'
  | 'submission'
  | 'completed'
  | 'unknown';

export type PipelineStageName =
  | 'ideation'
  | 'planning'
  | 'experiment'
  | 'analysis_report'
  | 'writing'
  | 'revision'
  | 'submission';

export interface ProjectMetrics {
  papers: number;
  experiments: number;
  references: number;
}

export interface RevisionSummary {
  rounds?: number;
  final_score?: number;
  best_score?: number;
  best_round?: number;
  accepted?: boolean;
}

export type SubmissionStatus =
  | 'untracked'
  | 'unverified'
  | 'drafting'
  | 'ready_to_submit'
  | 'submitted'
  | 'under_review'
  | 'pending_editor_decision'
  | 'major_revision'
  | 'minor_revision'
  | 'rejected'
  | 'accepted'
  | 'published'
  | 'on_hold'
  | 'withdrawn'
  | 'abandoned';

export type SubmissionScreeningDisposition = 'retain_candidate' | 'abandon';

export type SupportPublicationMode = 'zenodo_only' | 'github_zenodo' | 'not_required';
export type SupportPublicationStatus = 'planned' | 'prepared' | 'draft' | 'published' | 'update_required' | 'not_required';

export interface SupportPublication {
  mode: SupportPublicationMode | null;
  mode_label: string;
  mode_source?: string | null;
  status: SupportPublicationStatus | null;
  status_label: string;
  status_source?: string | null;
  requires_github: boolean;
  package_files: string[];
  zenodo: {
    environment?: 'sandbox' | 'production' | string | null;
    upload_type?: string | null;
    access_right?: string | null;
    license?: string | null;
    deposition_id?: number | string | null;
    record_id?: number | string | null;
    concept_record_id?: number | string | null;
    concept_doi?: string | null;
    concept_doi_url?: string | null;
    version_doi?: string | null;
    version_doi_url?: string | null;
    record_url?: string | null;
    version?: string | null;
    published_at?: string | null;
  };
  github: {
    repository_url?: string | null;
    release_url?: string | null;
    commit?: string | null;
  };
}

export interface SubmissionRound {
  round?: number | string;
  decision?: string;
  received_at?: string;
  feedback_files?: string[];
  response_file?: string;
  revision_version?: string;
  revised_by?: string[];
  changed_files?: Array<{
    path: string;
    summary?: string;
  }>;
  pull_request?: number | string;
  revision_commit?: string;
  resubmitted_at?: string;
  due_at?: string;
  notes?: string;
}

export interface AuthorPerson {
  name: string;
  name_zh?: string | null;
  display_name?: string;
  affiliation_ids?: string[];
  corresponding?: boolean;
  email?: string;
}

export interface AuthorAffiliation {
  id?: string;
  name: string;
  name_zh?: string;
}

export interface AuthorFunding {
  funder?: string;
  grant_number?: string;
  statement: string;
}

export interface TitleHistoryEntry {
  title: string;
  changed_at?: string;
  valid_from?: string;
  valid_to?: string;
  reason?: string;
}

export interface ResearchRecordFile {
  repository: string;
  path: string;
  relationship: string;
  source_label: string;
  updated_at?: string | null;
}

export interface ResearchRecordGroup {
  count: number;
  latest_updated_at?: string | null;
  files: ResearchRecordFile[];
  files_truncated: boolean;
}

export interface ResearchRecordSource {
  repository: string;
  path: string;
  relationship: string;
  label: string;
  matched_files: number;
  truncated: boolean;
}

export interface ResearchRecords {
  source_roots: ResearchRecordSource[];
  scan_truncated: boolean;
  generation: ResearchRecordGroup;
  experiments: ResearchRecordGroup;
  internal_revisions: ResearchRecordGroup;
}

export interface PaperTracking {
  tracked: boolean;
  status: SubmissionStatus;
  status_label: string;
  progress: number;
  terminal: boolean;
  terminal_outcome: 'accepted' | 'abandoned' | null;
  paper_id: string | null;
  paper_title: string | null;
  authors: string[];
  author_people: AuthorPerson[];
  author_affiliations: AuthorAffiliation[];
  author_funding: AuthorFunding[];
  authors_source: string | null;
  authors_status: string;
  authors_defaulted: boolean;
  root_path: string | null;
  target_journal: string | null;
  journal: string | null;
  submitted_by: string | null;
  submitted_by_source: string | null;
  submitted_at: string | null;
  manuscript_id: string | null;
  current_round: number | string | null;
  decision_at: string | null;
  rounds: SubmissionRound[];
  version: string | null;
  self_score: number | null;
  self_score_scale: number | null;
  support_score: number | null;
  support_publication: SupportPublication;
  needs_attention: string[];
  source: string | null;
  project_name: string | null;
  created_at: string | null;
  domain: string | null;
  subdomain: string | null;
  title_history: TitleHistoryEntry[];
  review_file: string | null;
  status_updated_at: string | null;
  quality_gate_status: 'passed' | 'frozen' | null;
  quality_gate_score: number | null;
  quality_gate_decision: string | null;
  quality_gate_revision_rounds: number | null;
  quality_gate_max_revision_rounds: number | null;
  screening_disposition: SubmissionScreeningDisposition | null;
  screening_label: string | null;
  screening_reason_codes: string[];
  screening_rationale: string | null;
  screening_compute_class: string | null;
  screening_open_data_basis: string | null;
  screening_next_evidence: string | null;
  screening_reviewed_at: string | null;
  research_records: Partial<ResearchRecords>;
}

export interface ProjectStatus {
  id: string;
  name: string;
  paper_id: string;
  paper_title: string;
  path: string;
  current_stage: StageName;
  progress: number;
  pipeline_state?: string | null;
  status_message?: string | null;
  run_id?: string | null;
  started_at?: string | null;
  completed_at?: string | null;
  metrics: ProjectMetrics;
  last_updated: string | null;
  has_pdf: boolean;
  pdf_path: string | null;
  source_path: string | null;
  proposal_path: string | null;
  blueprint_path: string | null;
  pipeline_results: Record<string, unknown>;
  revision: RevisionSummary | null;
  paper_tracking: PaperTracking;
}

export interface TimelineEvent {
  timestamp?: string;
  event?: string;
  message?: string;
  [key: string]: unknown;
}

export interface ExperimentInsights {
  status: Record<string, unknown> | null;
  report: Record<string, unknown> | null;
  summary: {
    state?: string | null;
    step?: string | null;
    message?: string | null;
    task_count?: number | null;
    completed_task_count?: number | null;
    failed_task_count?: number | null;
    reused_task_count?: number | null;
    execution_report_path?: string | null;
    task_events_path?: string | null;
    updated_at?: string | null;
  };
  recent_events: TimelineEvent[];
  execution_report_path?: string | null;
  task_events_path?: string | null;
}

export interface RepairRoundInsights {
  round: string;
  validation: Record<string, unknown> | null;
  result: Record<string, unknown> | null;
  budget: Record<string, unknown> | null;
  execution_report_path?: string | null;
  task_events_path?: string | null;
  recent_events: TimelineEvent[];
}

export interface ProjectInsights {
  pipeline_status: Record<string, unknown>;
  pipeline_events: TimelineEvent[];
  experiment: ExperimentInsights | null;
  repair_rounds: RepairRoundInsights[];
}

export interface ResourceUsage {
  cpu: { usage: number; cores: number };
  memory: { usage: number; used_gb: number; total_gb: number };
  gpu: { usage: number | null; memory_used_mb: number | null; memory_total_mb: number | null; name: string | null };
}

export interface DashboardStatus {
  timestamp: string;
  projects: { total: number; active: number; completed: number };
  resources: ResourceUsage;
}

export interface FileEntry {
  name: string;
  type: 'file' | 'directory';
  path: string;
  size?: number;
  modified?: string;
}

export interface FileListResponse {
  path: string;
  files: FileEntry[];
}

export interface FileContentResponse {
  content: string;
  content_type: string;
  size: number;
}

export interface RunRequest {
  topic: string;
  project_name?: string;
  start_from?: PipelineStageName;
  stop_after?: PipelineStageName;
  config?: string;
  model_provider?: string;
  model_id?: string;
}

export interface ApiModelProvider {
  id: string;
  label: string;
  models: string[];
  configured: boolean;
  key_env: string;
  local: boolean;
}

export interface ApiModelCatalog {
  providers: ApiModelProvider[];
  default: { provider: string; model: string } | null;
}

export interface TaskLogEntry {
  timestamp: string;
  message: string;
}

export interface TaskStatus {
  task_id: string;
  status: 'queued' | 'running' | 'completed' | 'failed' | 'interrupted' | 'error';
  topic: string;
  model_provider?: string | null;
  model_id?: string | null;
  project_name: string;
  project_root?: string;
  started_at: string;
  completed_at?: string;
  resumed_from?: string;
  current_stage: StageName;
  progress: number;
  logs: TaskLogEntry[];
  pipeline_state?: string;
  status_message?: string;
  error?: string;
}

export interface WsPayload {
  type: 'update';
  timestamp: string;
  projects: ProjectStatus[];
  resources: ResourceUsage;
  tasks: Record<string, TaskStatus>;
}
