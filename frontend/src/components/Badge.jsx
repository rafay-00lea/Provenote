export function Badge({ children, variant = 'default', size = 'sm', className = '' }) {
  const variantStyles = {
    default: 'bg-slate-100 text-slate-800 border-slate-200',
    primary: 'bg-blue-50 text-blue-700 border-blue-200',
    success: 'bg-emerald-50 text-emerald-700 border-emerald-200',
    warning: 'bg-amber-50 text-amber-700 border-amber-200',
    danger: 'bg-rose-50 text-rose-700 border-rose-200',
    purple: 'bg-purple-50 text-purple-700 border-purple-200',
    stale: 'bg-rose-100 text-rose-800 border-rose-300 font-semibold',
    suggestion: 'bg-indigo-50 text-indigo-700 border-indigo-200 font-medium',
  };

  const sizeStyles = {
    xs: 'px-1.5 py-0.5 text-xs',
    sm: 'px-2 py-0.5 text-xs',
    md: 'px-2.5 py-1 text-sm',
  };

  return (
    <span
      className={`inline-flex items-center gap-1 font-medium rounded-full border ${variantStyles[variant] || variantStyles.default} ${sizeStyles[size]} ${className}`}
    >
      {children}
    </span>
  );
}

export function RoleBadge({ role }) {
  const r = (role || '').toLowerCase();
  if (r === 'owner') return <Badge variant="purple">Owner</Badge>;
  if (r === 'editor') return <Badge variant="primary">Editor</Badge>;
  return <Badge variant="default">Viewer</Badge>;
}

export function DecisionStatusBadge({ status }) {
  const s = (status || '').toLowerCase();
  switch (s) {
    case 'active':
      return <Badge variant="success">Active</Badge>;
    case 'proposed':
      return <Badge variant="primary">Proposed</Badge>;
    case 'under_review':
      return <Badge variant="warning">Under Review</Badge>;
    case 'superseded':
      return <Badge variant="default">Superseded</Badge>;
    case 'revoked':
      return <Badge variant="danger">Revoked</Badge>;
    default:
      return <Badge variant="default">{status}</Badge>;
  }
}
