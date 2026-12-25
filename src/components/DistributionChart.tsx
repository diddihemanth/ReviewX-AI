interface BarItem {
  label: string;
  value: number;
  colorClass: string;
}

interface DistributionChartProps {
  title: string;
  items: BarItem[];
  emptyMessage?: string;
}

export function DistributionChart({
  title,
  items,
  emptyMessage = "No data yet.",
}: DistributionChartProps) {
  const total = items.reduce((acc, item) => acc + item.value, 0);
  const max = Math.max(1, ...items.map((i) => i.value));

  return (
    <div className="panel p-5">
      <div className="flex items-center justify-between">
        <h3 className="text-sm font-semibold text-slate-200">{title}</h3>
        <span className="font-mono text-xs text-slate-500">{total} total</span>
      </div>

      {total === 0 ? (
        <p className="mt-6 text-sm text-slate-500">{emptyMessage}</p>
      ) : (
        <div className="mt-4 space-y-3">
          {items.map((item) => {
            const widthPct = Math.max(item.value > 0 ? 4 : 0, Math.round((item.value / max) * 100));
            return (
              <div key={item.label}>
                <div className="mb-1 flex items-center justify-between text-xs">
                  <span className="truncate pr-2 text-slate-300">{item.label}</span>
                  <span className="font-mono text-slate-400">{item.value}</span>
                </div>
                <div className="h-2 w-full overflow-hidden rounded-full bg-canvas">
                  <div
                    className={`h-full rounded-full transition-all duration-300 ${item.colorClass}`}
                    style={{ width: `${widthPct}%` }}
                  />
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
