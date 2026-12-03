import { Loader2 } from 'lucide-react';

export function LoadingSpinner({ size = 'md', text = 'Loading...' }) {
  const sizeClasses = {
    sm: 'w-4 h-4',
    md: 'w-6 h-6',
    lg: 'w-10 h-10',
  };

  return (
    <div className="flex flex-col items-center justify-center p-8 text-slate-500 gap-3">
      <Loader2 className={`${sizeClasses[size] || sizeClasses.md} animate-spin text-blue-600`} />
      {text && <span className="text-sm font-medium">{text}</span>}
    </div>
  );
}

export function SkeletonRow() {
  return (
    <div className="animate-pulse flex space-x-4 p-4 border-b border-slate-100">
      <div className="rounded-full bg-slate-200 h-10 w-10"></div>
      <div className="flex-1 space-y-2 py-1">
        <div className="h-4 bg-slate-200 rounded w-3/4"></div>
        <div className="space-y-1">
          <div className="h-3 bg-slate-200 rounded"></div>
        </div>
      </div>
    </div>
  );
}
