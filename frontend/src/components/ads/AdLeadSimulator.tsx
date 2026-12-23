import { useEffect, useMemo, useState } from "react";
import {
  Calculator,
  ChevronDown,
  ChevronUp,
  DollarSign,
  Info,
  Sliders,
  Sparkles,
  Target,
  TrendingUp,
  Users,
} from "lucide-react";
import { simulateAdLeads } from "../../adsApi";
import type {
  AdCampaignWorkspace,
  AdLeadSimulationRequest,
  AdLeadSimulationResult,
  AdObjective,
  AdPlatform,
} from "../../adsTypes";

const DAYS_PER_MONTH = 30.4;

const SIMULATOR_INDUSTRIES = [
  "Local Service",
  "SaaS",
  "E-commerce",
  "B2B Enterprise",
  "Agency",
  "Healthcare",
  "Finance",
  "Real Estate",
  "Info Products",
  "Mobile App",
  "Generic",
];

const BENCHMARKS_USD: Record<string, { meta: [number, number, number]; google: [number, number, number] }> = {
  "Local Service": { meta: [1.65, 1.45, 7.5], google: [3.2, 4.1, 9.5] },
  SaaS: { meta: [2.4, 1.15, 4.2], google: [4.8, 3.2, 5.2] },
  "E-commerce": { meta: [1.15, 1.55, 3.1], google: [1.65, 3.6, 3.8] },
  "B2B Enterprise": { meta: [3.6, 0.95, 3.4], google: [6.9, 2.85, 4.5] },
  Healthcare: { meta: [1.85, 1.3, 6.4], google: [3.45, 3.8, 8.2] },
  Finance: { meta: [2.95, 1.05, 4.6], google: [5.4, 3.1, 5.8] },
  Agency: { meta: [2.55, 1.1, 4.8], google: [4.6, 3.0, 5.6] },
  "Real Estate": { meta: [1.7, 1.5, 5.5], google: [3.1, 3.9, 6.8] },
  "Info Products": { meta: [1.25, 1.4, 4.5], google: [2.1, 3.4, 5.0] },
  "Mobile App": { meta: [0.85, 1.65, 8.0], google: [1.35, 3.8, 9.0] },
  Generic: { meta: [1.8, 1.25, 4.8], google: [3.25, 3.3, 6.0] },
};

const OBJECTIVE_MULT: Record<AdObjective, [number, number]> = {
  LEADS: [1.0, 1.0],
  SALES: [1.08, 0.85],
  TRAFFIC: [0.78, 0.45],
  AWARENESS: [0.68, 0.25],
};

const COUNTRY_CPC: Record<string, number> = {
  US: 1.0,
  CA: 0.86,
  GB: 0.88,
  UK: 0.88,
  AU: 0.9,
  DE: 0.78,
  FR: 0.72,
  NL: 0.76,
  SG: 0.84,
  AE: 0.82,
  IN: 0.24,
  PH: 0.22,
  BR: 0.3,
  MX: 0.32,
  ZAR: 0.38,
  ZA: 0.38,
};

const CURRENCY_FX: Record<string, number> = {
  USD: 1.0,
  EUR: 0.92,
  GBP: 0.79,
  CAD: 1.36,
  AUD: 1.52,
  INR: 84.0,
  AED: 3.67,
  SGD: 1.34,
  BRL: 5.5,
  MXN: 19.5,
  ZAR: 18.0,
};

function roundMoney(val: number, currency: string): number {
  if ((currency === "INR" || currency === "JPY") && val >= 100) {
    return Math.round(val);
  }
  return Math.round(val * 100) / 100;
}

function scaleEfficiency(dailyUsd: number): number {
  if (dailyUsd <= 250) return 1.0;
  return Math.max(0.72, 1.0 - 0.08 * Math.log(dailyUsd / 250));
}

function computeLocalSimulation(req: AdLeadSimulationRequest): AdLeadSimulationResult {
  const currency = (req.currency || "USD").trim().toUpperCase();
  const country = (req.target_country || "US").trim().toUpperCase();
  const fx = CURRENCY_FX[currency] ?? 1.0;
  const countryFactor = COUNTRY_CPC[country] ?? 0.65;
  const [cpcObjMult, cvrObjMult] = OBJECTIVE_MULT[req.objective] ?? [1.0, 1.0];
  const bench = BENCHMARKS_USD[req.industry] ?? BENCHMARKS_USD.Generic;

  const platShares: Array<{ plat: "meta" | "google"; share: number; attr: string }> =
    req.platforms === "meta"
      ? [{ plat: "meta", share: 1.0, attr: "Meta 7d click / 1d view" }]
      : req.platforms === "google"
      ? [{ plat: "google", share: 1.0, attr: "Google Ads 30d click" }]
      : [
          { plat: "meta", share: 0.55, attr: "Meta 7d click / 1d view" },
          { plat: "google", share: 0.45, attr: "Google Ads 30d click" },
        ];

  const monthlyBudget = Math.round(req.daily_budget * DAYS_PER_MONTH * 100) / 100;
  const dailyUsd = req.daily_budget / Math.max(fx, 0.01);
  const scaleFactor = scaleEfficiency(dailyUsd);

  let totalImpr = 0;
  let totalClicks = 0;
  let totalCons = 0;
  let totalExp = 0;
  let totalOpt = 0;
  let hasOverride = false;

  const breakdowns = platShares.map(({ plat, share, attr }) => {
    const [baseCpcUsd, baseCtr, baseCvr] = bench[plat];
    let estCpc = baseCpcUsd * countryFactor * cpcObjMult * fx;
    const estCtr = Math.max(0.2, Math.min(20, baseCtr));
    let estCvr = baseCvr * cvrObjMult;
    let calNote = `${req.industry} (${country}) benchmark baseline`;

    if (req.custom_cpc && req.custom_cpc > 0) {
      estCpc =
        req.custom_cpc *
        (req.platforms === "both" ? (plat === "meta" ? 0.82 : 1.22) : 1.0);
      hasOverride = true;
      calNote = "Adjusted with custom CPC assumption";
    }
    if (req.custom_cvr_pct && req.custom_cvr_pct > 0) {
      estCvr = req.custom_cvr_pct;
      hasOverride = true;
      calNote = "Adjusted with custom landing page CVR%";
    }

    estCpc = Math.max(0.05 * fx, estCpc);
    estCvr = Math.max(0.2, Math.min(50, estCvr));

    const platDaily = Math.round(req.daily_budget * share * 100) / 100;
    const platMonthly = Math.round(monthlyBudget * share * 100) / 100;
    const clicks = Math.round((platMonthly / estCpc) * scaleFactor);
    const impr = Math.round(clicks / (estCtr / 100));

    const expLeads = Math.round(clicks * (estCvr / 100) * 10) / 10;
    const consLeads = Math.round(expLeads * 0.7 * 10) / 10;
    const optLeads = Math.round(expLeads * 1.32 * 10) / 10;

    totalImpr += impr;
    totalClicks += clicks;
    totalCons += consLeads;
    totalExp += expLeads;
    totalOpt += optLeads;

    return {
      platform: plat,
      attribution_window: attr,
      daily_spend: platDaily,
      monthly_spend: platMonthly,
      budget_share_pct: Math.round(share * 1000) / 10,
      estimated_cpc: roundMoney(estCpc, currency),
      estimated_ctr_pct: Math.round(estCtr * 100) / 100,
      estimated_cvr_pct: Math.round(estCvr * 100) / 100,
      estimated_impressions_monthly: impr,
      estimated_clicks_monthly: clicks,
      estimated_leads_monthly: {
        conservative: consLeads,
        expected: expLeads,
        optimistic: optLeads,
      },
      estimated_cpl: {
        conservative: consLeads > 0 ? roundMoney(platMonthly / consLeads, currency) : 0,
        expected: expLeads > 0 ? roundMoney(platMonthly / expLeads, currency) : 0,
        optimistic: optLeads > 0 ? roundMoney(platMonthly / optLeads, currency) : 0,
      },
      calibration_note: calNote,
    };
  });

  const blendedCpc = totalClicks > 0 ? roundMoney(monthlyBudget / totalClicks, currency) : 0;
  const blendedCtr = totalImpr > 0 ? Math.round((totalClicks / totalImpr) * 10000) / 100 : 0;
  const blendedCvr = totalClicks > 0 ? Math.round((totalExp / totalClicks) * 10000) / 100 : 0;

  const leadsMonthly = {
    conservative: Math.round(totalCons * 10) / 10,
    expected: Math.round(totalExp * 10) / 10,
    optimistic: Math.round(totalOpt * 10) / 10,
  };
  const leadsDaily = {
    conservative: Math.round((totalCons / DAYS_PER_MONTH) * 100) / 100,
    expected: Math.round((totalExp / DAYS_PER_MONTH) * 100) / 100,
    optimistic: Math.round((totalOpt / DAYS_PER_MONTH) * 100) / 100,
  };
  const cplRange = {
    conservative: leadsMonthly.conservative > 0 ? roundMoney(monthlyBudget / leadsMonthly.conservative, currency) : 0,
    expected: leadsMonthly.expected > 0 ? roundMoney(monthlyBudget / leadsMonthly.expected, currency) : 0,
    optimistic: leadsMonthly.optimistic > 0 ? roundMoney(monthlyBudget / leadsMonthly.optimistic, currency) : 0,
  };

  let recDaily = null;
  let recMonthly = null;
  if (req.target_leads_monthly && req.target_leads_monthly > 0 && cplRange.expected > 0) {
    const mCons = roundMoney(req.target_leads_monthly * cplRange.conservative, currency);
    const mExp = roundMoney(req.target_leads_monthly * cplRange.expected, currency);
    const mOpt = roundMoney(req.target_leads_monthly * cplRange.optimistic, currency);
    recMonthly = { conservative: mCons, expected: mExp, optimistic: mOpt };
    recDaily = {
      conservative: roundMoney(mCons / DAYS_PER_MONTH, currency),
      expected: roundMoney(mExp / DAYS_PER_MONTH, currency),
      optimistic: roundMoney(mOpt / DAYS_PER_MONTH, currency),
    };
  }

  let estCustomers = null;
  let estRevenue = null;
  let estRoas: number | null = null;
  if (req.close_rate_pct && req.close_rate_pct > 0) {
    const cf = req.close_rate_pct / 100;
    estCustomers = {
      conservative: Math.round(leadsMonthly.conservative * cf * 10) / 10,
      expected: Math.round(leadsMonthly.expected * cf * 10) / 10,
      optimistic: Math.round(leadsMonthly.optimistic * cf * 10) / 10,
    };
    if (req.avg_deal_value && req.avg_deal_value > 0) {
      estRevenue = {
        conservative: roundMoney(estCustomers.conservative * req.avg_deal_value, currency),
        expected: roundMoney(estCustomers.expected * req.avg_deal_value, currency),
        optimistic: roundMoney(estCustomers.optimistic * req.avg_deal_value, currency),
      };
      estRoas = monthlyBudget > 0 ? Math.round((estRevenue.expected / monthlyBudget) * 100) / 100 : null;
    }
  }

  const baseEffPerDollar = totalExp / Math.max(monthlyBudget, 1);
  const spendCurve = [0.25, 0.5, 0.75, 1.0, 1.5, 2.0, 3.0].map((mult) => {
    const ptDaily = Math.max(1, roundMoney(req.daily_budget * mult, currency));
    const ptMonthly = Math.round(ptDaily * DAYS_PER_MONTH * 100) / 100;
    const ptScale = scaleEfficiency(ptDaily / Math.max(fx, 0.01)) / Math.max(scaleFactor, 0.01);
    const ptExp = Math.round(ptMonthly * baseEffPerDollar * ptScale * 10) / 10;
    return {
      daily_budget: ptDaily,
      monthly_budget: ptMonthly,
      conservative_leads: Math.round(ptExp * 0.7 * 10) / 10,
      expected_leads: ptExp,
      optimistic_leads: Math.round(ptExp * 1.32 * 10) / 10,
      expected_cpl: ptExp > 0 ? roundMoney(ptMonthly / ptExp, currency) : 0,
    };
  });

  const scenarios = [
    { tier: "starter", label: "Starter Test", mult: 0.5 },
    { tier: "current", label: "Planned Budget", mult: 1.0 },
    { tier: "growth", label: "Growth Push", mult: 1.75 },
    { tier: "scale", label: "Aggressive Scale", mult: 3.0 },
  ].map(({ tier, label, mult }) => {
    const scDaily = Math.max(1, roundMoney(req.daily_budget * mult, currency));
    const scMonthly = Math.round(scDaily * DAYS_PER_MONTH * 100) / 100;
    const scScale = scaleEfficiency(scDaily / Math.max(fx, 0.01)) / Math.max(scaleFactor, 0.01);
    const scClicks = Math.round(totalClicks * mult * scScale);
    const scExp = Math.round(scMonthly * baseEffPerDollar * scScale * 10) / 10;
    const scCust = req.close_rate_pct ? Math.round(scExp * (req.close_rate_pct / 100) * 10) / 10 : null;
    const scRev =
      scCust !== null && req.avg_deal_value ? roundMoney(scCust * req.avg_deal_value, currency) : null;
    return {
      tier,
      label,
      daily_budget: scDaily,
      monthly_budget: scMonthly,
      expected_clicks_monthly: scClicks,
      expected_leads_monthly: {
        conservative: Math.round(scExp * 0.7 * 10) / 10,
        expected: scExp,
        optimistic: Math.round(scExp * 1.32 * 10) / 10,
      },
      expected_cpl: scExp > 0 ? roundMoney(scMonthly / scExp, currency) : 0,
      estimated_customers_monthly: scCust,
      estimated_revenue_monthly: scRev,
    };
  });

  return {
    currency,
    industry: req.industry,
    objective: req.objective,
    platforms: req.platforms,
    target_country: country,
    daily_budget: req.daily_budget,
    monthly_budget: monthlyBudget,
    calibration_source: hasOverride ? "custom_override" : "industry_benchmark",
    calibration_label: hasOverride
      ? "Custom Funnel Overrides Applied"
      : `${req.industry} (${country}) Industry Benchmarks`,
    estimated_impressions_monthly: totalImpr,
    estimated_clicks_monthly: totalClicks,
    estimated_ctr_pct: blendedCtr,
    estimated_cpc: blendedCpc,
    estimated_cvr_pct: blendedCvr,
    estimated_leads_daily: leadsDaily,
    estimated_leads_monthly: leadsMonthly,
    estimated_cpl: cplRange,
    target_leads_monthly: req.target_leads_monthly ?? null,
    recommended_daily_budget_for_target: recDaily,
    recommended_monthly_budget_for_target: recMonthly,
    close_rate_pct: req.close_rate_pct ?? null,
    avg_deal_value: req.avg_deal_value ?? null,
    estimated_customers_monthly: estCustomers,
    estimated_revenue_monthly: estRevenue,
    estimated_roas: estRoas,
    platform_breakdown: breakdowns,
    spend_curve: spendCurve,
    scenarios,
    assumptions_summary: [
      `Blended estimated CPC: ${currency} ${blendedCpc} across ${req.platforms.toUpperCase()} (${country} market tier).`,
      `Assumed landing conversion rate (CVR): ${blendedCvr}% with ${blendedCtr}% CTR for ${req.objective} objective.`,
      "Range reflects -30% conservative variance (cold-start/learning) to +32% optimistic variance (strong creative & page match).",
    ],
    disclaimer:
      "Estimation only — actual lead volume and Cost Per Lead depend on ad creative quality, offer strength, landing page speed/CVR, seasonal auction competition, and conversion tracking accuracy.",
  };
}

function formatMoney(amount: number, currency: string): string {
  const code = (currency || "USD").toUpperCase();
  const rounded =
    code === "INR" || code === "JPY" || amount >= 1000
      ? Math.round(amount).toLocaleString()
      : amount.toLocaleString(undefined, { minimumFractionDigits: 0, maximumFractionDigits: 2 });
  return `${code} ${rounded}`;
}

export interface AdLeadSimulatorProps {
  campaign?: AdCampaignWorkspace | null;
  compact?: boolean;
  externalValues?: {
    industry: string;
    objective: AdObjective;
    platforms: AdPlatform;
    dailyBudget: number;
    currency: string;
    targetCountry: string;
  };
  onApplyBudget?: (dailyBudget: number) => void;
}

export function AdLeadSimulator({
  campaign,
  compact = false,
  externalValues,
  onApplyBudget,
}: AdLeadSimulatorProps) {
  const [industry, setIndustry] = useState(
    externalValues?.industry || campaign?.request.industry || "Local Service"
  );
  const [objective, setObjective] = useState<AdObjective>(
    externalValues?.objective || campaign?.request.objective || "LEADS"
  );
  const [platforms, setPlatforms] = useState<AdPlatform>(
    externalValues?.platforms || campaign?.request.platforms || "both"
  );
  const [dailyBudget, setDailyBudget] = useState<number>(
    externalValues?.dailyBudget || campaign?.request.daily_budget || 50
  );
  const [currency, setCurrency] = useState(
    externalValues?.currency || campaign?.request.currency || "USD"
  );
  const [targetCountry, setTargetCountry] = useState(
    externalValues?.targetCountry || campaign?.request.target_country || "US"
  );
  const [budgetMode, setBudgetMode] = useState<"daily" | "monthly">("monthly");
  const [targetLeadsMonthly, setTargetLeadsMonthly] = useState<number>(30);
  const [showAssumptions, setShowAssumptions] = useState(false);
  const [customCpc, setCustomCpc] = useState<string>("");
  const [customCvr, setCustomCvr] = useState<string>("");
  const [closeRatePct, setCloseRatePct] = useState<string>("20");
  const [avgDealValue, setAvgDealValue] = useState<string>("");
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);
  const [serverResult, setServerResult] = useState<AdLeadSimulationResult | null>(
    campaign?.unit_economics.lead_simulation ?? null
  );

  // Sync from external campaign or new-campaign form props when they change
  useEffect(() => {
    if (externalValues) {
      setIndustry(externalValues.industry || "Local Service");
      setObjective(externalValues.objective || "LEADS");
      setPlatforms(externalValues.platforms || "both");
      if (externalValues.dailyBudget > 0) setDailyBudget(externalValues.dailyBudget);
      if (externalValues.currency) setCurrency(externalValues.currency);
      if (externalValues.targetCountry) setTargetCountry(externalValues.targetCountry);
    }
  }, [
    externalValues?.industry,
    externalValues?.objective,
    externalValues?.platforms,
    externalValues?.dailyBudget,
    externalValues?.currency,
    externalValues?.targetCountry,
  ]);

  useEffect(() => {
    if (campaign && !externalValues) {
      setIndustry(campaign.request.industry);
      setObjective(campaign.request.objective);
      setPlatforms(campaign.request.platforms);
      setDailyBudget(campaign.request.daily_budget);
      setCurrency(campaign.request.currency);
      setTargetCountry(campaign.request.target_country);
      if (campaign.unit_economics.lead_simulation) {
        setServerResult(campaign.unit_economics.lead_simulation);
      }
    }
  }, [campaign?.campaign_id, campaign?.updated_at]);

  const simRequest: AdLeadSimulationRequest = useMemo(() => {
    const cpcNum = Number(customCpc);
    const cvrNum = Number(customCvr);
    const closeNum = Number(closeRatePct);
    const dealNum = Number(avgDealValue);
    return {
      industry,
      objective,
      platforms,
      daily_budget: Math.max(1, Number(dailyBudget) || 1),
      currency: (currency || "USD").trim().toUpperCase(),
      target_country: (targetCountry || "US").trim().toUpperCase(),
      target_leads_monthly: targetLeadsMonthly > 0 ? Math.round(targetLeadsMonthly) : null,
      custom_cpc: customCpc.trim() && cpcNum > 0 ? cpcNum : null,
      custom_cvr_pct: customCvr.trim() && cvrNum > 0 ? cvrNum : null,
      close_rate_pct: closeRatePct.trim() && closeNum > 0 ? closeNum : null,
      avg_deal_value: avgDealValue.trim() && dealNum > 0 ? dealNum : null,
      campaign_id: campaign?.campaign_id ?? null,
    };
  }, [
    industry,
    objective,
    platforms,
    dailyBudget,
    currency,
    targetCountry,
    targetLeadsMonthly,
    customCpc,
    customCvr,
    closeRatePct,
    avgDealValue,
    campaign?.campaign_id,
  ]);

  const instantResult = useMemo(() => computeLocalSimulation(simRequest), [simRequest]);

  // Authoritative server sync (debounced) so live campaign calibration from Meta/Google snapshots applies
  useEffect(() => {
    let active = true;
    const timer = window.setTimeout(() => {
      void simulateAdLeads(simRequest)
        .then((res) => {
          if (active) setServerResult(res);
        })
        .catch(() => {
          // Keep instant client calculation seamlessly if offline/unauthenticated
        });
    }, 220);
    return () => {
      active = false;
      window.clearTimeout(timer);
    };
  }, [simRequest]);

  const sim = useMemo(() => {
    if (
      serverResult &&
      Math.abs(serverResult.daily_budget - simRequest.daily_budget) < 0.05 &&
      serverResult.industry === simRequest.industry &&
      serverResult.platforms === simRequest.platforms &&
      serverResult.objective === simRequest.objective &&
      serverResult.currency === simRequest.currency &&
      serverResult.target_country === simRequest.target_country &&
      serverResult.target_leads_monthly === (simRequest.target_leads_monthly ?? null) &&
      (serverResult.close_rate_pct ?? null) === (simRequest.close_rate_pct ?? null) &&
      (serverResult.avg_deal_value ?? null) === (simRequest.avg_deal_value ?? null) &&
      simRequest.custom_cpc == null &&
      simRequest.custom_cvr_pct == null &&
      serverResult.calibration_source === "live_campaign_metrics"
    ) {
      return serverResult;
    }
    return instantResult;
  }, [serverResult, instantResult, simRequest]);

  const fx = CURRENCY_FX[sim.currency] ?? 1.0;
  const sliderMinDaily = Math.max(1, Math.round(5 * fx));
  const sliderMaxDaily = Math.max(500, Math.round(600 * fx));
  const displayedBudget =
    budgetMode === "daily" ? dailyBudget : Math.round(dailyBudget * DAYS_PER_MONTH);

  const handleBudgetInput = (val: number) => {
    const safe = Math.max(1, val || 1);
    if (budgetMode === "daily") {
      setDailyBudget(safe);
    } else {
      setDailyBudget(Math.max(1, Math.round((safe / DAYS_PER_MONTH) * 100) / 100));
    }
  };

  // Compact preview inside New Campaign Builder
  if (compact) {
    return (
      <div className="rounded-xl border border-indigo-200 bg-gradient-to-br from-indigo-50/80 via-white to-emerald-50/50 p-4 text-xs">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 font-bold text-slate-900">
            <Calculator className="h-4 w-4 text-indigo-600" />
            Live Spend-to-Lead Estimation Preview
          </div>
          <span className="rounded-full bg-indigo-100 px-2.5 py-0.5 text-[10px] font-semibold text-indigo-800">
            {sim.calibration_label}
          </span>
        </div>

        <div className="mt-3 grid gap-2.5 sm:grid-cols-4">
          <div className="rounded-lg border border-slate-200 bg-white p-2.5">
            <div className="text-[10px] font-semibold uppercase text-slate-500">Monthly Spend</div>
            <div className="mt-0.5 text-sm font-bold text-slate-900">
              {formatMoney(sim.monthly_budget, sim.currency)}
            </div>
            <div className="text-[10px] text-slate-500">
              {formatMoney(sim.daily_budget, sim.currency)} / day
            </div>
          </div>
          <div className="rounded-lg border border-emerald-200 bg-emerald-50/60 p-2.5">
            <div className="text-[10px] font-semibold uppercase text-emerald-800">Expected Leads / Mo</div>
            <div className="mt-0.5 text-sm font-bold text-emerald-950">
              {Math.round(sim.estimated_leads_monthly.conservative)} – {Math.round(sim.estimated_leads_monthly.optimistic)}
            </div>
            <div className="text-[10px] text-emerald-700">
              Midpoint: ~{Math.round(sim.estimated_leads_monthly.expected)} leads/mo
            </div>
          </div>
          <div className="rounded-lg border border-slate-200 bg-white p-2.5">
            <div className="text-[10px] font-semibold uppercase text-slate-500">Est. Cost Per Lead</div>
            <div className="mt-0.5 text-sm font-bold text-slate-900">
              {formatMoney(sim.estimated_cpl.expected, sim.currency)}
            </div>
            <div className="text-[10px] text-slate-500">
              Est. CPC {formatMoney(sim.estimated_cpc, sim.currency)} • CVR {sim.estimated_cvr_pct}%
            </div>
          </div>
          <div className="rounded-lg border border-indigo-200 bg-white p-2.5">
            <label className="block text-[10px] font-semibold uppercase text-indigo-800">
              Goal: Leads / Mo
            </label>
            <div className="mt-1 flex items-center gap-1.5">
              <input
                type="number"
                min={1}
                value={targetLeadsMonthly}
                onChange={(e) => setTargetLeadsMonthly(Math.max(1, Number(e.target.value) || 1))}
                className="w-16 rounded border border-slate-300 px-1.5 py-0.5 text-xs font-bold text-slate-900"
              />
              {sim.recommended_daily_budget_for_target && onApplyBudget && (
                <button
                  type="button"
                  onClick={() =>
                    onApplyBudget(Math.round(sim.recommended_daily_budget_for_target!.expected))
                  }
                  className="rounded bg-indigo-600 px-2 py-1 text-[10px] font-semibold text-white hover:bg-indigo-700"
                >
                  Use {formatMoney(sim.recommended_daily_budget_for_target.expected, sim.currency)}/d
                </button>
              )}
            </div>
          </div>
        </div>
        <p className="mt-2 text-[11px] text-slate-500">
          <Info className="mr-1 inline h-3 w-3 text-slate-400" />
          {sim.disclaimer}
        </p>
      </div>
    );
  }

  // SVG Chart geometry for Spend vs Expected Leads curve
  const chartData = useMemo(() => {
    const pts = sim.spend_curve;
    if (!pts.length) return null;
    const w = 560;
    const h = 185;
    const padL = 44;
    const padR = 20;
    const padT = 18;
    const padB = 28;
    const maxLeads = Math.max(
      ...pts.map((p) => p.optimistic_leads),
      sim.target_leads_monthly || 0,
      10
    );
    const minSpend = pts[0].monthly_budget;
    const maxSpend = Math.max(pts[pts.length - 1].monthly_budget, minSpend + 1);

    const coords = pts.map((p) => {
      const x = padL + ((p.monthly_budget - minSpend) / (maxSpend - minSpend)) * (w - padL - padR);
      const yCons = h - padB - (p.conservative_leads / maxLeads) * (h - padT - padB);
      const yExp = h - padB - (p.expected_leads / maxLeads) * (h - padT - padB);
      const yOpt = h - padB - (p.optimistic_leads / maxLeads) * (h - padT - padB);
      return { ...p, x, yCons, yExp, yOpt };
    });

    const expPath = coords.map((c, i) => `${i === 0 ? "M" : "L"}${c.x.toFixed(1)},${c.yExp.toFixed(1)}`).join(" ");
    const bandPath = [
      ...coords.map((c, i) => `${i === 0 ? "M" : "L"}${c.x.toFixed(1)},${c.yOpt.toFixed(1)}`),
      ...[...coords].reverse().map((c) => `L${c.x.toFixed(1)},${c.yCons.toFixed(1)}`),
      "Z",
    ].join(" ");

    const currentPt = coords.find((c) => Math.abs(c.daily_budget - sim.daily_budget) < 0.5) ?? coords[3];
    const targetY =
      sim.target_leads_monthly && sim.target_leads_monthly <= maxLeads
        ? h - padB - (sim.target_leads_monthly / maxLeads) * (h - padT - padB)
        : null;

    return { w, h, padL, padR, padT, padB, maxLeads, coords, expPath, bandPath, currentPt, targetY };
  }, [sim]);

  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
      {/* Header */}
      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-100 pb-4">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <span className="inline-flex h-7 w-7 items-center justify-center rounded-lg bg-indigo-50 text-indigo-600">
              <Calculator className="h-4 w-4" />
            </span>
            <h3 className="text-base font-bold text-slate-900">
              Ad Spend &amp; Lead Estimation Simulator
            </h3>
            <span
              className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                sim.calibration_source === "live_campaign_metrics"
                  ? "bg-emerald-50 text-emerald-700 ring-1 ring-emerald-600/20"
                  : "bg-indigo-50 text-indigo-700 ring-1 ring-indigo-600/20"
              }`}
            >
              {sim.calibration_label}
            </span>
          </div>
          <p className="mt-1 text-xs text-slate-600">
            Simulate how many leads you can expect for a given ad budget — or enter the leads you need to see how much to spend.
          </p>
        </div>

        <div className="flex items-center gap-1 rounded-xl bg-slate-100 p-1 text-xs font-semibold">
          <button
            type="button"
            onClick={() => setBudgetMode("daily")}
            className={`rounded-lg px-3 py-1 transition ${
              budgetMode === "daily" ? "bg-white text-slate-900 shadow-xs" : "text-slate-600 hover:text-slate-900"
            }`}
          >
            Daily Budget
          </button>
          <button
            type="button"
            onClick={() => setBudgetMode("monthly")}
            className={`rounded-lg px-3 py-1 transition ${
              budgetMode === "monthly" ? "bg-white text-slate-900 shadow-xs" : "text-slate-600 hover:text-slate-900"
            }`}
          >
            Monthly Budget
          </button>
        </div>
      </div>

      <div className="mt-5 grid gap-6 lg:grid-cols-12">
        {/* Left Controls */}
        <div className="space-y-4 lg:col-span-5">
          {/* Spend Slider + Numeric Input */}
          <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-4">
            <div className="flex items-center justify-between gap-2">
              <label className="text-xs font-bold text-slate-800">
                {budgetMode === "daily" ? "Daily Ad Spend" : "Monthly Ad Spend"}
              </label>
              <div className="flex items-center gap-1.5">
                <span className="text-xs font-bold text-slate-500">{sim.currency}</span>
                <input
                  type="number"
                  min={1}
                  value={displayedBudget}
                  onChange={(e) => handleBudgetInput(Number(e.target.value))}
                  className="w-28 rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-right text-sm font-bold text-slate-900"
                />
              </div>
            </div>

            <input
              type="range"
              min={budgetMode === "daily" ? sliderMinDaily : Math.round(sliderMinDaily * DAYS_PER_MONTH)}
              max={budgetMode === "daily" ? sliderMaxDaily : Math.round(sliderMaxDaily * DAYS_PER_MONTH)}
              step={budgetMode === "daily" ? Math.max(1, Math.round(fx)) : Math.max(10, Math.round(25 * fx))}
              value={Math.min(
                budgetMode === "daily" ? sliderMaxDaily : Math.round(sliderMaxDaily * DAYS_PER_MONTH),
                displayedBudget
              )}
              onChange={(e) => handleBudgetInput(Number(e.target.value))}
              className="mt-3 w-full accent-indigo-600"
            />
            <div className="mt-1 flex items-center justify-between text-[11px] text-slate-500">
              <span>
                {budgetMode === "daily"
                  ? `≈ ${formatMoney(sim.monthly_budget, sim.currency)} / month`
                  : `≈ ${formatMoney(sim.daily_budget, sim.currency)} / day`}
              </span>
              <div className="flex gap-1.5">
                {[25, 50, 100, 250].map((usdPreset) => {
                  const presetDaily = Math.round(usdPreset * fx);
                  return (
                    <button
                      key={usdPreset}
                      type="button"
                      onClick={() => setDailyBudget(presetDaily)}
                      className={`rounded px-1.5 py-0.5 text-[10px] font-semibold transition ${
                        Math.abs(dailyBudget - presetDaily) < 2
                          ? "bg-indigo-600 text-white"
                          : "bg-white text-slate-600 ring-1 ring-slate-200 hover:bg-slate-100"
                      }`}
                    >
                      {formatMoney(budgetMode === "daily" ? presetDaily : Math.round(presetDaily * DAYS_PER_MONTH), sim.currency)}
                    </button>
                  );
                })}
              </div>
            </div>
          </div>

          {/* Requirement / Target Leads Calculator */}
          <div className="rounded-xl border border-indigo-200 bg-indigo-50/50 p-4">
            <div className="flex items-center justify-between gap-2">
              <label className="flex items-center gap-1.5 text-xs font-bold text-indigo-950">
                <Target className="h-3.5 w-3.5 text-indigo-600" />
                Owner Requirement: Target Leads / Month
              </label>
              <input
                type="number"
                min={1}
                max={50000}
                value={targetLeadsMonthly}
                onChange={(e) => setTargetLeadsMonthly(Math.max(1, Number(e.target.value) || 1))}
                className="w-24 rounded-lg border border-indigo-300 bg-white px-2.5 py-1 text-right text-sm font-bold text-indigo-950"
              />
            </div>

            {sim.recommended_monthly_budget_for_target && sim.recommended_daily_budget_for_target && (
              <div className="mt-3 rounded-lg bg-white p-3 text-xs ring-1 ring-indigo-100">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-slate-600">Recommended Spend for {targetLeadsMonthly} leads:</span>
                  <button
                    type="button"
                    onClick={() =>
                      setDailyBudget(Math.max(1, Math.round(sim.recommended_daily_budget_for_target!.expected)))
                    }
                    className="rounded-lg bg-indigo-600 px-2.5 py-1 text-[11px] font-semibold text-white hover:bg-indigo-700"
                  >
                    Apply {formatMoney(sim.recommended_daily_budget_for_target.expected, sim.currency)}/day
                  </button>
                </div>
                <div className="mt-1.5 flex flex-wrap items-baseline justify-between gap-2">
                  <span className="text-sm font-bold text-indigo-950">
                    {formatMoney(sim.recommended_monthly_budget_for_target.optimistic, sim.currency)} –{" "}
                    {formatMoney(sim.recommended_monthly_budget_for_target.conservative, sim.currency)} / mo
                  </span>
                  <span className="text-[11px] text-slate-500">
                    Midpoint: {formatMoney(sim.recommended_monthly_budget_for_target.expected, sim.currency)}/mo (
                    {formatMoney(sim.recommended_daily_budget_for_target.expected, sim.currency)}/day)
                  </span>
                </div>
              </div>
            )}
          </div>

          {/* Market & Platform Selectors */}
          <div className="grid grid-cols-2 gap-2.5 text-xs">
            <div>
              <label className="mb-1 block text-[11px] font-semibold text-slate-600">Industry</label>
              <select
                value={industry}
                onChange={(e) => setIndustry(e.target.value)}
                className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 font-medium text-slate-800"
              >
                {SIMULATOR_INDUSTRIES.map((ind) => (
                  <option key={ind} value={ind}>
                    {ind}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1 block text-[11px] font-semibold text-slate-600">Platforms</label>
              <select
                value={platforms}
                onChange={(e) => setPlatforms(e.target.value as AdPlatform)}
                className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 font-medium text-slate-800"
              >
                <option value="both">Meta + Google (55/45)</option>
                <option value="meta">Meta Ads Only</option>
                <option value="google">Google Ads Only</option>
              </select>
            </div>
            <div>
              <label className="mb-1 block text-[11px] font-semibold text-slate-600">Objective</label>
              <select
                value={objective}
                onChange={(e) => setObjective(e.target.value as AdObjective)}
                className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 font-medium text-slate-800"
              >
                <option value="LEADS">Leads</option>
                <option value="SALES">Sales</option>
                <option value="TRAFFIC">Traffic</option>
                <option value="AWARENESS">Awareness</option>
              </select>
            </div>
            <div className="grid grid-cols-2 gap-1.5">
              <div>
                <label className="mb-1 block text-[11px] font-semibold text-slate-600">Country</label>
                <input
                  type="text"
                  maxLength={2}
                  value={targetCountry}
                  onChange={(e) => setTargetCountry(e.target.value.toUpperCase())}
                  className="w-full rounded-lg border border-slate-300 px-2 py-1.5 font-semibold uppercase text-slate-800"
                />
              </div>
              <div>
                <label className="mb-1 block text-[11px] font-semibold text-slate-600">Currency</label>
                <input
                  type="text"
                  maxLength={4}
                  value={currency}
                  onChange={(e) => setCurrency(e.target.value.toUpperCase())}
                  className="w-full rounded-lg border border-slate-300 px-2 py-1.5 font-semibold uppercase text-slate-800"
                />
              </div>
            </div>
          </div>

          {/* Optional Funnel Assumptions */}
          <div className="rounded-xl border border-slate-200 bg-white">
            <button
              type="button"
              onClick={() => setShowAssumptions((v) => !v)}
              className="flex w-full items-center justify-between px-3.5 py-2.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
            >
              <span className="inline-flex items-center gap-1.5">
                <Sliders className="h-3.5 w-3.5 text-indigo-600" />
                Tune Funnel Assumptions (CPC, CVR%, Close Rate, Deal Value)
              </span>
              {showAssumptions ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
            </button>
            {showAssumptions && (
              <div className="grid grid-cols-2 gap-2.5 border-t border-slate-100 p-3.5 text-xs">
                <div>
                  <label className="mb-1 block text-[11px] text-slate-500">
                    Custom CPC ({sim.currency})
                  </label>
                  <input
                    type="number"
                    step="0.1"
                    min="0"
                    placeholder={`Auto (${sim.estimated_cpc})`}
                    value={customCpc}
                    onChange={(e) => setCustomCpc(e.target.value)}
                    className="w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-[11px] text-slate-500">Landing CVR (%)</label>
                  <input
                    type="number"
                    step="0.1"
                    min="0"
                    max="80"
                    placeholder={`Auto (${sim.estimated_cvr_pct}%)`}
                    value={customCvr}
                    onChange={(e) => setCustomCvr(e.target.value)}
                    className="w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-[11px] text-slate-500">Lead-to-Sale Close (%)</label>
                  <input
                    type="number"
                    step="1"
                    min="0"
                    max="100"
                    placeholder="e.g. 20"
                    value={closeRatePct}
                    onChange={(e) => setCloseRatePct(e.target.value)}
                    className="w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-[11px] text-slate-500">
                    Avg Deal Value ({sim.currency})
                  </label>
                  <input
                    type="number"
                    step="10"
                    min="0"
                    placeholder="e.g. 500"
                    value={avgDealValue}
                    onChange={(e) => setAvgDealValue(e.target.value)}
                    className="w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
                  />
                </div>
              </div>
            )}
          </div>
        </div>

        {/* Right Dashboard Outputs: KPI Cards + Spend-vs-Lead Curve */}
        <div className="space-y-4 lg:col-span-7">
          {/* 4 Estimation KPI Cards */}
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <div className="rounded-xl border border-emerald-200 bg-emerald-50/70 p-3.5">
              <div className="flex items-center justify-between text-[11px] font-semibold uppercase text-emerald-800">
                <span>Est. Leads / Mo</span>
                <Users className="h-3.5 w-3.5" />
              </div>
              <div className="mt-1 text-2xl font-bold text-emerald-950">
                {Math.round(sim.estimated_leads_monthly.expected)}
              </div>
              <div className="mt-0.5 text-[11px] font-medium text-emerald-800">
                Range: {Math.round(sim.estimated_leads_monthly.conservative)} –{" "}
                {Math.round(sim.estimated_leads_monthly.optimistic)} / mo
              </div>
            </div>

            <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-3.5">
              <div className="flex items-center justify-between text-[11px] font-semibold uppercase text-slate-600">
                <span>Est. Cost / Lead</span>
                <DollarSign className="h-3.5 w-3.5 text-indigo-600" />
              </div>
              <div className="mt-1 text-xl font-bold text-slate-900">
                {formatMoney(sim.estimated_cpl.expected, sim.currency)}
              </div>
              <div className="mt-0.5 text-[11px] text-slate-500">
                {formatMoney(sim.estimated_cpl.optimistic, sim.currency)} –{" "}
                {formatMoney(sim.estimated_cpl.conservative, sim.currency)}
              </div>
            </div>

            <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-3.5">
              <div className="flex items-center justify-between text-[11px] font-semibold uppercase text-slate-600">
                <span>Est. Traffic / Mo</span>
                <TrendingUp className="h-3.5 w-3.5 text-indigo-600" />
              </div>
              <div className="mt-1 text-xl font-bold text-slate-900">
                {sim.estimated_clicks_monthly.toLocaleString()} clicks
              </div>
              <div className="mt-0.5 text-[11px] text-slate-500">
                ~{sim.estimated_impressions_monthly.toLocaleString()} impr ({sim.estimated_ctr_pct}% CTR)
              </div>
            </div>

            <div className="rounded-xl border border-indigo-200 bg-indigo-50/60 p-3.5">
              <div className="flex items-center justify-between text-[11px] font-semibold uppercase text-indigo-800">
                <span>{sim.estimated_revenue_monthly ? "Est. Revenue" : "Est. Customers"}</span>
                <Sparkles className="h-3.5 w-3.5" />
              </div>
              <div className="mt-1 text-xl font-bold text-indigo-950">
                {sim.estimated_revenue_monthly
                  ? formatMoney(sim.estimated_revenue_monthly.expected, sim.currency)
                  : sim.estimated_customers_monthly
                  ? `${sim.estimated_customers_monthly.expected} sales`
                  : `${sim.estimated_leads_daily.expected}/day`}
              </div>
              <div className="mt-0.5 text-[11px] text-indigo-800">
                {sim.estimated_roas
                  ? `~${sim.estimated_roas}x est. ROAS`
                  : sim.estimated_customers_monthly
                  ? `At ${sim.close_rate_pct}% close rate`
                  : `Est. CVR ${sim.estimated_cvr_pct}%`}
              </div>
            </div>
          </div>

          {/* Interactive Spend vs Expected Leads Curve */}
          {chartData && (
            <div className="rounded-xl border border-slate-200 bg-slate-50/60 p-4">
              <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                <div>
                  <div className="text-xs font-bold text-slate-900">
                    Spend vs. Expected Monthly Leads Curve
                  </div>
                  <div className="text-[11px] text-slate-500">
                    Shaded band = Conservative to Optimistic range • Hover any point to inspect
                  </div>
                </div>
                {hoverIdx !== null && chartData.coords[hoverIdx] && (
                  <div className="rounded-lg bg-slate-900 px-2.5 py-1 text-[11px] font-medium text-white">
                    {formatMoney(chartData.coords[hoverIdx].monthly_budget, sim.currency)}/mo →{" "}
                    {Math.round(chartData.coords[hoverIdx].conservative_leads)}–
                    {Math.round(chartData.coords[hoverIdx].optimistic_leads)} leads (mid{" "}
                    {Math.round(chartData.coords[hoverIdx].expected_leads)})
                  </div>
                )}
              </div>

              <svg viewBox={`0 0 ${chartData.w} ${chartData.h}`} className="h-44 w-full overflow-visible">
                {/* Grid lines */}
                {[0, 0.5, 1].map((frac) => {
                  const y =
                    chartData.h -
                    chartData.padB -
                    frac * (chartData.h - chartData.padT - chartData.padB);
                  const val = Math.round(frac * chartData.maxLeads);
                  return (
                    <g key={frac}>
                      <line
                        x1={chartData.padL}
                        y1={y}
                        x2={chartData.w - chartData.padR}
                        y2={y}
                        stroke="#e2e8f0"
                        strokeDasharray="3 3"
                      />
                      <text
                        x={chartData.padL - 6}
                        y={y + 3}
                        textAnchor="end"
                        className="fill-slate-400 text-[10px]"
                      >
                        {val}
                      </text>
                    </g>
                  );
                })}

                {/* Target leads horizontal line */}
                {chartData.targetY !== null && (
                  <g>
                    <line
                      x1={chartData.padL}
                      y1={chartData.targetY}
                      x2={chartData.w - chartData.padR}
                      y2={chartData.targetY}
                      stroke="#f59e0b"
                      strokeWidth="1.5"
                      strokeDasharray="5 4"
                    />
                    <text
                      x={chartData.w - chartData.padR}
                      y={chartData.targetY - 4}
                      textAnchor="end"
                      className="fill-amber-700 text-[10px] font-semibold"
                    >
                      Goal: {sim.target_leads_monthly} leads/mo
                    </text>
                  </g>
                )}

                {/* Confidence Band */}
                <path d={chartData.bandPath} fill="#4f46e5" fillOpacity="0.13" />

                {/* Expected Midpoint Line */}
                <path
                  d={chartData.expPath}
                  fill="none"
                  stroke="#4f46e5"
                  strokeWidth="2.5"
                  strokeLinecap="round"
                />

                {/* Interactive Points */}
                {chartData.coords.map((pt, idx) => {
                  const isCurrent = Math.abs(pt.daily_budget - sim.daily_budget) < 0.5;
                  return (
                    <g key={idx}>
                      <circle
                        cx={pt.x}
                        cy={pt.yExp}
                        r={isCurrent ? 6 : hoverIdx === idx ? 5.5 : 3.5}
                        fill={isCurrent ? "#059669" : "#4f46e5"}
                        stroke="#ffffff"
                        strokeWidth="2"
                      />
                      <text
                        x={pt.x}
                        y={chartData.h - 8}
                        textAnchor="middle"
                        className="fill-slate-500 text-[9px]"
                      >
                        {Math.round(pt.monthly_budget).toLocaleString()}
                      </text>
                      <rect
                        x={pt.x - 18}
                        y={0}
                        width={36}
                        height={chartData.h}
                        fill="transparent"
                        className="cursor-pointer"
                        onMouseEnter={() => setHoverIdx(idx)}
                        onMouseLeave={() => setHoverIdx(null)}
                        onClick={() => setDailyBudget(pt.daily_budget)}
                      />
                    </g>
                  );
                })}
              </svg>
            </div>
          )}

          {/* Platform Split Breakdown */}
          {sim.platform_breakdown.length > 0 && (
            <div className={`grid gap-3 ${sim.platform_breakdown.length > 1 ? "sm:grid-cols-2" : ""}`}>
              {sim.platform_breakdown.map((pb) => (
                <div
                  key={pb.platform}
                  className="rounded-xl border border-slate-200 bg-white p-3.5 text-xs"
                >
                  <div className="flex items-center justify-between">
                    <span
                      className={`font-bold uppercase ${
                        pb.platform === "meta" ? "text-blue-700" : "text-emerald-700"
                      }`}
                    >
                      {pb.platform === "meta" ? "Meta Ads" : "Google Ads"} ({pb.budget_share_pct}%)
                    </span>
                    <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] text-slate-600">
                      {pb.attribution_window}
                    </span>
                  </div>
                  <div className="mt-2 grid grid-cols-3 gap-2 text-[11px]">
                    <div>
                      <div className="text-slate-500">Monthly Spend</div>
                      <div className="font-bold text-slate-900">
                        {formatMoney(pb.monthly_spend, sim.currency)}
                      </div>
                    </div>
                    <div>
                      <div className="text-slate-500">Est. Leads</div>
                      <div className="font-bold text-emerald-700">
                        {Math.round(pb.estimated_leads_monthly.conservative)}–
                        {Math.round(pb.estimated_leads_monthly.optimistic)}
                      </div>
                    </div>
                    <div>
                      <div className="text-slate-500">Est. CPL</div>
                      <div className="font-bold text-slate-900">
                        {formatMoney(pb.estimated_cpl.expected, sim.currency)}
                      </div>
                    </div>
                  </div>
                  <div className="mt-1.5 text-[10px] text-slate-500">{pb.calibration_note}</div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Budget Scenario Tiers Table */}
      <div className="mt-5 overflow-x-auto rounded-xl border border-slate-200">
        <table className="w-full text-left text-xs">
          <thead className="bg-slate-50 text-[11px] uppercase text-slate-500">
            <tr>
              <th className="px-3.5 py-2.5 font-semibold">Scenario Tier</th>
              <th className="px-3.5 py-2.5 font-semibold">Daily Spend</th>
              <th className="px-3.5 py-2.5 font-semibold">Monthly Spend</th>
              <th className="px-3.5 py-2.5 font-semibold">Est. Clicks / Mo</th>
              <th className="px-3.5 py-2.5 font-semibold">Expected Leads / Mo</th>
              <th className="px-3.5 py-2.5 font-semibold">Est. CPL</th>
              <th className="px-3.5 py-2.5 text-right font-semibold">Action</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {sim.scenarios.map((sc) => {
              const isSelected = Math.abs(sc.daily_budget - sim.daily_budget) < 0.5;
              return (
                <tr
                  key={sc.tier}
                  className={isSelected ? "bg-indigo-50/50" : "hover:bg-slate-50/70"}
                >
                  <td className="px-3.5 py-2.5 font-bold text-slate-900">{sc.label}</td>
                  <td className="px-3.5 py-2.5 text-slate-700">
                    {formatMoney(sc.daily_budget, sim.currency)}
                  </td>
                  <td className="px-3.5 py-2.5 font-semibold text-slate-900">
                    {formatMoney(sc.monthly_budget, sim.currency)}
                  </td>
                  <td className="px-3.5 py-2.5 text-slate-700">
                    {sc.expected_clicks_monthly.toLocaleString()}
                  </td>
                  <td className="px-3.5 py-2.5 font-bold text-emerald-700">
                    {Math.round(sc.expected_leads_monthly.conservative)} –{" "}
                    {Math.round(sc.expected_leads_monthly.optimistic)} (mid{" "}
                    {Math.round(sc.expected_leads_monthly.expected)})
                  </td>
                  <td className="px-3.5 py-2.5 text-slate-700">
                    {formatMoney(sc.expected_cpl, sim.currency)}
                  </td>
                  <td className="px-3.5 py-2.5 text-right">
                    <button
                      type="button"
                      onClick={() => {
                        setDailyBudget(sc.daily_budget);
                        onApplyBudget?.(sc.daily_budget);
                      }}
                      className="rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-[11px] font-semibold text-slate-800 hover:bg-slate-100"
                    >
                      {isSelected ? "Active" : "Simulate"}
                    </button>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      {/* Honest Estimation Disclaimer */}
      <div className="mt-4 flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50/60 px-3.5 py-2.5 text-[11px] text-amber-900">
        <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-600" />
        <div>
          <strong>Estimation Disclaimer:</strong> {sim.disclaimer}
        </div>
      </div>
    </section>
  );
}
