import Link from "next/link";

export default function HomePage() {
  return (
    <div className="space-y-12 py-8">
      <section className="rounded-2xl border border-slate-200 bg-white p-10 shadow-sm">
        <p className="text-xs font-semibold uppercase tracking-wider text-indigo-600">
          Marketplace Visual QC &amp; Auto-Fix
        </p>
        <h1 className="mt-3 text-4xl font-bold tracking-tight text-slate-900">
          Ship Compliant Product Images Across Amazon India &amp; Shopify
        </h1>
        <p className="mt-4 max-w-2xl text-base text-slate-600">
          Deterministic CPU pre-filtering, calibrated defect detection, conditional background
          remediation, and a strict Do-No-Harm post-fix re-audit gate.
        </p>
        <div className="mt-8 flex flex-wrap gap-4">
          <Link
            href="/audit"
            className="rounded-lg bg-indigo-600 px-5 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700"
          >
            Run Free Compliance Audit
          </Link>
          <Link
            href="/dashboard"
            className="rounded-lg border border-slate-300 bg-white px-5 py-2.5 text-sm font-semibold text-slate-700 hover:bg-slate-50"
          >
            Open Batch Dashboard
          </Link>
        </div>
      </section>

      <section className="grid gap-6 md:grid-cols-3">
        <div className="rounded-xl border border-slate-200 bg-white p-6">
          <h2 className="text-base font-semibold text-slate-900">Amazon India Main</h2>
          <p className="mt-2 text-sm text-slate-600">
            Enforces pure-white borders, 1:1 aspect ratio, minimum 1000px target resolution, and
            zero watermarks or promo badges.
          </p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-6">
          <h2 className="text-base font-semibold text-slate-900">Shopify Clean</h2>
          <p className="mt-2 text-sm text-slate-600">
            Flexible storefront aspect ratios with calibrated blur, exposure, and clutter checks.
          </p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-6">
          <h2 className="text-base font-semibold text-slate-900">Do-No-Harm Gate</h2>
          <p className="mt-2 text-sm text-slate-600">
            Every remediated image is re-audited before delivery and automatically reverted if any
            regression is detected.
          </p>
        </div>
      </section>
    </div>
  );
}
