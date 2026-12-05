import type { ReplayRun } from "@/lib/types";

export function ReplayList({ replays }: { replays: ReplayRun[] }) {
  return (
    <div className="space-y-3 text-sm" data-replay-list>
      <p className="text-muted-foreground">
        Historical replay is shadow mode only. Calibration does not change production
        scoring weights. Mock AI gateway only.
      </p>
      {replays.length === 0 ? (
        <p className="text-muted-foreground">No replay runs for this tenant.</p>
      ) : (
        <ul className="space-y-2">
          {replays.map((replay) => (
            <li key={replay.id} className="border-l border-primary pl-3">
              <p>
                <span className="font-mono">{replay.display_id}</span> · {replay.mode} ·{" "}
                {replay.status}
              </p>
              <p className="text-muted-foreground">
                sample {(replay.metrics?.sample_size as number | undefined) ?? 0}
                {replay.metrics?.precision != null
                  ? ` · precision ${String(replay.metrics.precision)}`
                  : ""}
                {replay.calibration?.brier_score != null
                  ? ` · Brier ${replay.calibration.brier_score}`
                  : ""}
                {" · weights unchanged"}
              </p>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
