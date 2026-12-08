"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { ApiError, commitBatch, createBatch, uploadFileToPresignedUrl } from "@/lib/api";

type PendingUpload = {
  file: File;
  previewUrl: string;
  productTitle: string;
  productCategory: string;
  status: "idle" | "uploading" | "uploaded" | "error";
};

export default function DashboardPage() {
  const router = useRouter();
  const [profile, setProfile] = useState("amazon_in_main_v1");
  const [autoFix, setAutoFix] = useState(true);
  const [apiKey, setApiKey] = useState("");
  const [selectedFiles, setSelectedFiles] = useState<PendingUpload[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (typeof window !== "undefined") {
      setApiKey(window.localStorage.getItem("vqc_api_key") || "");
    }
    return () => {
      selectedFiles.forEach((f) => URL.revokeObjectURL(f.previewUrl));
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleSaveKey = (val: string) => {
    setApiKey(val);
    if (typeof window !== "undefined") {
      window.localStorage.setItem("vqc_api_key", val);
    }
  };

  const addFiles = (files: FileList | null) => {
    if (!files) return;
    const next: PendingUpload[] = Array.from(files).map((file) => ({
      file,
      previewUrl: URL.createObjectURL(file),
      productTitle: file.name.replace(/\.[^.]+$/, ""),
      productCategory: "Footwear",
      status: "idle",
    }));
    setSelectedFiles((prev) => [...prev, ...next]);
  };

  const handleUploadAndRun = async (e: React.FormEvent) => {
    e.preventDefault();
    if (selectedFiles.length === 0) {
      setError("Please select at least one JPEG, PNG, or WebP image.");
      return;
    }
    setError(null);
    setLoading(true);
    try {
      const created = await createBatch(
        profile,
        selectedFiles.map((f) => ({
          filename: f.file.name,
          content_type: f.file.type || "image/jpeg",
          product_title: f.productTitle,
          product_category: f.productCategory,
          auto_fix: autoFix,
        }))
      );

      const targets = created.upload_targets || [];
      for (let i = 0; i < targets.length; i++) {
        setSelectedFiles((prev) =>
          prev.map((item, idx) => (idx === i ? { ...item, status: "uploading" } : item))
        );
        try {
          await uploadFileToPresignedUrl(targets[i].upload_url, selectedFiles[i].file);
          setSelectedFiles((prev) =>
            prev.map((item, idx) => (idx === i ? { ...item, status: "uploaded" } : item))
          );
        } catch (uploadErr) {
          setSelectedFiles((prev) =>
            prev.map((item, idx) => (idx === i ? { ...item, status: "error" } : item))
          );
          throw uploadErr;
        }
      }

      await commitBatch(created.batch_id);
      router.push(`/dashboard/batches/${created.batch_id}`);
    } catch (err) {
      if (err instanceof ApiError) {
        setError(`${err.code}: ${err.message}`);
      } else if (err instanceof Error) {
        setError(err.message);
      } else {
        setError("Failed to create batch.");
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <h1 className="text-2xl font-bold text-slate-900">Batch Upload &amp; QC Console</h1>

      <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
        <form onSubmit={handleUploadAndRun} className="space-y-4">
          <div>
            <label className="block text-xs font-medium text-slate-700">
              Dev API Key (stored in localStorage)
            </label>
            <input
              type="password"
              placeholder="X-API-Key"
              value={apiKey}
              onChange={(e) => handleSaveKey(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
            />
          </div>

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

          <div
            onDragOver={(e) => e.preventDefault()}
            onDrop={(e) => {
              e.preventDefault();
              addFiles(e.dataTransfer.files);
            }}
            className="rounded-lg border-2 border-dashed border-slate-300 p-6 text-center hover:border-indigo-400"
          >
            <p className="text-sm text-slate-600">
              Drag &amp; drop product images here, or select files:
            </p>
            <input
              type="file"
              multiple
              accept="image/jpeg,image/png,image/webp"
              onChange={(e) => addFiles(e.target.files)}
              className="mt-3 text-sm"
            />
          </div>

          {selectedFiles.length > 0 && (
            <div className="space-y-2">
              {selectedFiles.map((item, idx) => (
                <div
                  key={idx}
                  className="flex items-center gap-3 rounded-lg border border-slate-200 p-2.5"
                >
                  <img
                    src={item.previewUrl}
                    alt={item.file.name}
                    className="h-12 w-12 rounded object-cover"
                  />
                  <div className="flex-1 space-y-1">
                    <div className="flex items-center justify-between text-xs text-slate-500">
                      <span>{item.file.name}</span>
                      <span>{(item.file.size / 1024).toFixed(1)} KB</span>
                    </div>
                    <input
                      type="text"
                      value={item.productTitle}
                      onChange={(e) =>
                        setSelectedFiles((prev) =>
                          prev.map((p, i) =>
                            i === idx ? { ...p, productTitle: e.target.value } : p
                          )
                        )
                      }
                      className="w-full rounded border border-slate-300 px-2 py-1 text-xs"
                    />
                  </div>
                  <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-700">
                    {item.status}
                  </span>
                </div>
              ))}
            </div>
          )}

          <label className="flex items-center gap-2 text-sm text-slate-700">
            <input
              type="checkbox"
              checked={autoFix}
              onChange={(e) => setAutoFix(e.target.checked)}
            />
            Enable Stage 2 Auto-Fix Remediation
          </label>

          <button
            type="submit"
            disabled={loading}
            className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-50"
          >
            {loading ? "Uploading & Running..." : "Upload & Run Visual QC"}
          </button>
        </form>

        {error && (
          <div className="mt-4 rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-700">
            {error}
          </div>
        )}
      </div>
    </div>
  );
}
