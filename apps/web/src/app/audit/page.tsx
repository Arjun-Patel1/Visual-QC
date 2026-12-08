"use client";

import { useState } from "react";
import Link from "next/link";
import { ApiError, auditByFile, auditByUrl, type JobItemResult } from "@/lib/api";

export default function PublicAuditPage() {
  const [tab, setTab] = useState<"url" | "upload">("url");
  const [url, setUrl] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [profile, setProfile] = useState("amazon_in_main_v1");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<JobItemResult | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setResult(null);
    setLoading(true);
    try {
      if (tab === "url") {
        const res = await auditByUrl(url, profile);
        setResult(res);
      } else {
        if (!file) {
          setError("Please select an image file.");
          return;
        }
        const res = await auditByFile(file, profile);
        setResult(res);
      }
    } catch (err) {
      if (err instanceof ApiError) {
        setError(`${err.code}: ${err.message}`);
      } else {
        setError("Unexpected error running audit.");
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Free Marketplace Compliance Audit</h1>
        <p className="mt-1 text-sm text-slate-600">
          Runs Stage 0 + Stage 1 compliance checks instantly (no credit required).
        </p>
      </div>

      <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="mb-4 flex gap-2 border-b border-slate-200 pb-3">
          <button
            type="button"
            onClick={() => setTab("url")}
            className={`rounded-md px-3 py-1.5 text-sm font-medium ${
              tab === "url" ? "bg-indigo-600 text-white" : "text-slate-600 hover:bg-slate-100"
            }`}
          >
            Audit by Product URL
          </button>
          <button
            type="button"
            onClick={() => setTab("upload")}
            className={`rounded-md px-3 py-1.5 text-sm font-medium ${
              tab === "upload" ? "bg-indigo-600 text-white" : "text-slate-600 hover:bg-slate-100"
            }`}
          >
            Upload Image
          </button>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="block text-xs font-medium text-slate-700">Rule Profile</label>
            <select
              value={profile}
              onChange={(e) => setProfile(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
            >
              <option value="amazon_in_main_v1">Amazon India Main (v1)</option>
              <option value="shopify_clean_v1">Shopify Clean (v1)</option>
            </select>
          </div>

          {tab === "url" ? (
            <div>
              <label className="block text-xs font-medium text-slate-700">Image URL</label>
              <input
                type="url"
                required
                placeholder="https://example.com/product.jpg"
                value={url}
                onChange={(e) => setUrl(e.target.value)}
                className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
          ) : (
            <div>
              <label className="block text-xs font-medium text-slate-700">Image File</label>
              <input
                type="file"
                accept="image/jpeg,image/png,image/webp"
                onChange={(e) => setFile(e.target.files?.[0] || null)}
                className="mt-1 w-full text-sm"
              />
            </div>
          )}

          <button
            type="submit"
            disabled={loading}
            className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-50"
          >
            {loading ? "Auditing..." : "Run Audit"}
          </button>
        </form>

        {error && (
          <div className="mt-4 rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-700">
            {error}
          </div>
        )}
      </div>

      {result && (
        <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
          <div className="flex items-center justify-between">
            <span
              className={`rounded-full px-3 py-1 text-xs font-semibold ${
                result.compliance_before
                  ? "bg-emerald-100 text-emerald-800"
                  : "bg-rose-100 text-rose-800"
              }`}
            >
              {result.compliance_before ? "COMPLIANT" : "NON-COMPLIANT"}
            </span>
            <span className="text-xs text-slate-500">
              Latency: {result.latency_ms.toFixed(1)} ms
            </span>
          </div>

          {result.violations.length > 0 && (
            <ul className="mt-4 space-y-2 text-sm">
              {result.violations.map((v, i) => (
                <li key={i} className="rounded-md bg-slate-50 p-3">
                  <div className="font-semibold text-slate-900">
                    {v.rule_id} &middot; {v.action}
                  </div>
                  <div className="text-xs text-slate-600">{v.message}</div>
                </li>
              ))}
            </ul>
          )}

          <div className="mt-6">
            <Link
              href="/dashboard"
              className="inline-block rounded-lg bg-slate-900 px-4 py-2 text-xs font-semibold text-white hover:bg-slate-800"
            >
              Fix Automatically in Dashboard &rarr;
            </Link>
          </div>
        </div>
      )}
    </div>
  );
}
