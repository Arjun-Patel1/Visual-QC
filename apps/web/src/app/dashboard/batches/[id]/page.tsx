"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { getBatch, submitOverride, subscribeBatchStream, type BatchSummary } from "@/lib/api";
import { MaskEditor } from "@/components/MaskEditor";

export default function BatchDetailPage() {
  const params = useParams<{ id: string }>();
  const batchId = params.id;
  const [batch, setBatch] = useState<BatchSummary | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!batchId) return;
    const fetchBatch = () => {
      getBatch(batchId)
        .then(setBatch)
        .catch((err) => setError(err?.message || "Failed to load batch"));
    };

    fetchBatch();
    const interval = setInterval(fetchBatch, 2000);

    const es = subscribeBatchStream(batchId, (ev) => {
      setBatch((prev) => {
        if (!prev) return prev;
        return {
          ...prev,
          items: prev.items.map((it) =>
            it.item_id === ev.item_id ? { ...it, status: ev.status } : it
          ),
        };
      });
    });

    return () => {
      clearInterval(interval);
      es.close();
    };
  }, [batchId]);

  if (error) {
    return (
      <div className="rounded-lg border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">
        {error}
      </div>
    );
  }

  if (!batch) {
    return <div className="text-sm text-slate-500">Loading batch {batchId}...</div>;
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-bold text-slate-900">Batch {batch.batch_id}</h1>
          <p className="text-xs text-slate-500">
            Profile: {batch.rule_profile_id} &middot; Status: {batch.status}
          </p>
        </div>
      </div>

      <div className="grid gap-6">
        {batch.items.map((item) => (
          <div key={item.item_id} className="space-y-3">
            <div className="flex items-center justify-between rounded-lg border border-slate-200 bg-white px-4 py-3 text-sm">
              <span className="font-mono text-xs text-slate-700">{item.item_id}</span>
              <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-semibold text-slate-800">
                {item.status}
              </span>
            </div>
            {item.result_json && (
              <MaskEditor
                originalUrl={item.original_url || item.upload_url || "/placeholder.png"}
                fixedUrl={item.fixed_url || undefined}
                defects={[]}
                violations={item.result_json.violations}
                revertedToOriginal={item.result_json.remediation.reverted_to_original}
                onOverride={async (type, notes) => {
                  await submitOverride(item.item_id, type, notes);
                }}
              />
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
