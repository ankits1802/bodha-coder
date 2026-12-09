interface CrossMarkProps {
  className?: string;
  size?: number;
}

export function CrossMark({ className = "", size = 12 }: CrossMarkProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 16 16" aria-hidden="true" className={className}>
      <path d="M4 4L12 12M12 4L4 12" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="square" />
    </svg>
  );
}
