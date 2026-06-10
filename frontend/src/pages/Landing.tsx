import { I } from '../components/icons';

interface LandingProps {
  onPickStart: () => void;
  onPickList: () => void;
  jobCount: number;
}

export function Landing({ onPickStart, onPickList, jobCount }: LandingProps) {
  return (
    <div className="landing-v2">
      {/* Page header */}
      <div className="lv2-head">
        <div>
          <h1 className="lv2-title">ICC XML v2 Converter</h1>
          <p className="lv2-sub">Upload any XML or JSON feed and get a fully validated ICC v2 document back in seconds.</p>
        </div>
      </div>

      {/* Action cards */}
      <div className="lv2-cards">
        <button className="lv2-card lv2-card-primary" onClick={onPickStart}>
          <div className="lv2-card-icon accent"><I.Upload /></div>
          <div className="lv2-card-body">
            <div className="lv2-card-title">Start a new conversion</div>
            <div className="lv2-card-desc">Upload an XML or JSON file, or paste a URL. Runs through all six stages with live progress and full token tracking.</div>
            <div className="lv2-card-formats">
              <span className="lv2-badge">XML</span>
              <span className="lv2-badge">JSON</span>
              <span className="lv2-badge">URL</span>
            </div>
          </div>
          <div className="lv2-card-arrow"><I.ArrowRight /></div>
        </button>

        <button className="lv2-card" onClick={onPickList}>
          <div className="lv2-card-icon neutral"><I.List /></div>
          <div className="lv2-card-body">
            <div className="lv2-card-title">View all jobs</div>
            <div className="lv2-card-desc">Monitor running conversions, inspect token usage and cost, resume paused jobs, or retry failures.</div>
            <div className="lv2-card-formats">
              <span className="lv2-badge neutral">{jobCount} job{jobCount !== 1 ? 's' : ''}</span>
              <span className="lv2-badge neutral">Live updates</span>
            </div>
          </div>
          <div className="lv2-card-arrow"><I.ArrowRight /></div>
        </button>
      </div>

      {/* Info strip */}
      <div className="lv2-info">
        <div className="lv2-info-item"><I.Check /> Fully audited — every node classified and logged</div>
        <div className="lv2-info-item"><I.Zap /> Real-time progress with per-stage timing</div>
        <div className="lv2-info-item"><I.Activity /> Token and cost tracked for every run</div>
      </div>
    </div>
  );
}
