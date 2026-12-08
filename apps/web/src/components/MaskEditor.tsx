"use client";

import { useState } from "react";
import type { DefectBox, Violation } from "@/lib/api";

interface MaskEditorProps {
  originalUrl: string;
  fixedUrl?: string;
  defects: DefectBox[];
  violations: Violation[];
  revertedToOriginal: boolean;
  onOverride: (overrideType: string, notes?: string) => Promise<void> | void;
}

const FALLBACK_IMG =
  "data:image/svg+xml;utf8," +
  encodeURIComponent(
    `<svg xmlns="http://www.w3.org/2000/svg" width="600" height="600" viewBox="0 0 600 600"><rect width="600" height="600" fill="#ffffff"/><rect x="150" y="150" width="300" height="300" rx="24" fill="#e2e8f0" stroke="#94a3b8" stroke-width="4"/><text x="300" y="310" text-anchor="middle" font-family="sans-serif" font-size="24" fill="#475569">Product Image</text></svg>`
  );

export function MaskEditor({
  originalUrl,
  fixedUrl,
  defects,
  violations,
  revertedToOriginal,
  onOverride,
}: MaskEditorProps) {
  const [sliderPct, setSliderPct] = useState(50);
  const [showBoxes, setShowBoxes] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [imgError, setImgError] = useState(false);
  const [feedbackMsg, setFeedbackMsg] = useState<string | null>(null);
  const displayOriginalUrl =
    imgError || !originalUrl || originalUrl === "/placeholder.png" ? FALLBACK_IMG : originalUrl;

  const handleAction = async (type: string) => {
    setSubmitting(true);
    setFeedbackMsg(null);
    try {
      await onOverride(type);
      setFeedbackMsg(`Recorded: ${type}`);
    } catch (err) {
      setFeedbackMsg(err instanceof Error ? err.message : "Failed to record override");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <h3 className="text-sm font-semibold text-slate-900">Before / After Inspector</h3>
          {revertedToOriginal && (
            <span className="rounded-full bg-amber-100 px-3 py-0.5 text-xs font-medium text-amber-800">
              Do No Harm Gate: Reverted to Original
            </span>
          )}
        </div>
        <label className="flex items-center gap-2 text-xs text-slate-600">
          <input
            type="checkbox"
            checked={showBoxes}
            onChange={(e) => setShowBoxes(e.target.checked)}
            className="rounded border-slate-300"
          />
          Show Defect Boxes ({defects.length})
        </label>
      </div>

      <div className="relative mx-auto aspect-square w-full max-w-md overflow-hidden rounded-lg border border-slate-200 bg-slate-100">
        {/* Original Image */}
        <img
          src={displayOriginalUrl}
          alt="Original"
          onError={() => setImgError(true)}
          className="h-full w-full object-contain"
        />

        {/* Fixed Overlay clipped by slider */}
        {fixedUrl && (
          <div
            className="absolute inset-0 overflow-hidden"
            style={{ clipPath: `inset(0 ${100 - sliderPct}% 0 0)` }}
          >
            <img src={fixedUrl} alt="Remediated" className="h-full w-full object-contain" />
          </div>
        )}

        {/* SVG Defect Bounding Boxes */}
        {showBoxes && defects.length > 0 && (
          <svg
            viewBox="0 0 1000 1000"
            className="pointer-events-none absolute inset-0 h-full w-full"
          >
            {defects.map((d, idx) => {
              const [x1, y1, x2, y2] = d.bbox_xyxy;
              return (
                <g key={idx}>
                  <rect
                    x={x1}
                    y={y1}
                    width={Math.max(1, x2 - x1)}
                    height={Math.max(1, y2 - y1)}
                    fill="none"
                    stroke="#ef4444"
                    strokeWidth="4"
                  />
                  <text x={x1 + 4} y={Math.max(16, y1 - 6)} fill="#ef4444" fontSize="22">
                    {d.label} ({Math.round(d.confidence * 100)}%)
                  </text>
                </g>
              );
            })}
          </svg>
        )}
      </div>

      {fixedUrl && (
        <div className="mx-auto mt-3 max-w-md">
          <input
            type="range"
            min={0}
            max={100}
            value={sliderPct}
            onChange={(e) => setSliderPct(Number(e.target.value))}
            className="w-full"
            aria-label="Before and after comparison slider"
          />
        </div>
      )}

      {violations.length > 0 && (
        <ul className="mt-4 space-y-1 text-xs text-slate-700">
          {violations.map((v, i) => (
            <li key={i} className="rounded bg-slate-50 px-2.5 py-1.5">
              <span className="font-semibold">{v.rule_id}</span> ({v.severity}): {v.message}
            </li>
          ))}
        </ul>
      )}

      <div className="mt-4 flex flex-wrap gap-2">
        <button
          disabled={submitting}
          onClick={() => handleAction("APPROVED")}
          className="rounded-md bg-emerald-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-emerald-700 disabled:opacity-50"
        >
          Approve
        </button>
        <button
          disabled={submitting}
          onClick={() => handleAction("REMEDIATION_UNDO")}
          className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
        >
          Undo Remediation
        </button>
        <button
          disabled={submitting}
          onClick={() => handleAction("FALSE_POSITIVE_REJECT")}
          className="rounded-md border border-rose-300 bg-rose-50 px-3 py-1.5 text-xs font-medium text-rose-700 hover:bg-rose-100 disabled:opacity-50"
        >
          Report False Positive
        </button>
      </div>
      {feedbackMsg && (
        <p className="mt-2 text-xs font-medium text-indigo-700">{feedbackMsg}</p>
      )}
    </div>
  );
}
