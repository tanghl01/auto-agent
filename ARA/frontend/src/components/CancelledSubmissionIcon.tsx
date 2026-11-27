interface Props {
  label?: string;
}

export function CancelledSubmissionIcon({ label = '投稿已取消' }: Props) {
  return (
    <span className="submission-cancel-icon" title={label} aria-label={label}>
      <svg viewBox="0 0 24 24" aria-hidden="true">
        <circle cx="12" cy="12" r="8.5" />
        <path d="M6 6l12 12" />
      </svg>
    </span>
  );
}
