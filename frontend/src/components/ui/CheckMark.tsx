interface CheckMarkProps {
  className?: string;
  size?: number;
}

export function CheckMark({ className = "", size = 12 }: CheckMarkProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 16 16" aria-hidden="true" className={className}>
      <polyline points="3,8.5 6.5,12 13,4" fill="none" stroke="currentColor" strokeWidth="2" strokeLinejoin="miter" strokeLinecap="square" />
    </svg>
  );
}
