export const ARRANGEMENT_LABEL: Record<string, string> = {
  remote: "Remote", hybrid: "Hybrid", onsite: "Onsite", field_based: "Field-based", unknown: "Not stated",
};
export const EXPERIENCE_LABEL: Record<string, string> = {
  fresher: "Fresher", "0-2": "0–2 years", "2-5": "2–5 years", "5-8": "5–8 years", "8+": "8+ years", unknown: "Not stated",
};
export const INDIA_LABEL: Record<string, string> = { yes: "Open to India", no: "Not open to India", unclear: "India: unclear" };
export const STATUS_LABEL: Record<string, string> = {
  verified_open: "Verified open", open_unverified: "Not verified yet", closing_soon: "Closing soon", expired: "Expired",
  removed: "Removed", verification_required: "Lead, needs checking",
};
export const EMPLOYMENT_LABEL: Record<string, string> = {
  full_time: "Full-time", part_time: "Part-time", contract: "Contract", freelance: "Freelance", internship: "Internship",
  consultancy: "Consultancy", temporary: "Temporary", unknown: "Not stated",
};
export const STAGE_LABEL: Record<string, string> = {
  interested: "Interested", saved: "Saved", applied: "Applied", recruiter_contacted: "Recruiter contacted",
  assessment: "Assessment", interview_scheduled: "Interview scheduled", interview_completed: "Interview completed",
  offer_received: "Offer received", rejected: "Rejected", withdrawn: "Withdrawn",
};
export const CATEGORY_LABEL: Record<string, string> = {
  carbon: "Carbon markets", cdr: "Carbon removal (CDR)", mrv: "MRV / dMRV", esg: "ESG", sustainability: "Corporate sustainability",
  climate_finance: "Climate finance", carbon_accounting: "Carbon / GHG accounting", agriculture: "Agriculture & soil carbon",
  biochar: "Biochar", nbs: "Nature-based solutions", renewable_energy: "Renewable energy", climate_tech: "Climate tech",
  circular_economy: "Circular economy", biodiversity: "Biodiversity & conservation", climate_policy: "Climate policy",
  climate_risk: "Climate risk & adaptation", hydrogen: "Green hydrogen", supply_chain: "Sustainable supply chains",
  lca: "Life cycle assessment", consulting: "Environmental consulting", development: "International development",
};

let regionNames: Intl.DisplayNames | null = null;
export function countryName(code: string) {
  if (code === "other") return "Other";
  try {
    regionNames ??= new Intl.DisplayNames(["en"], { type: "region" });
    return regionNames.of(code) ?? code;
  } catch {
    return code;
  }
}

export function labelFor(kind: string, key: string): string {
  if (key === "other") return "Other";
  switch (kind) {
    case "country": return countryName(key);
    case "industry": return CATEGORY_LABEL[key] ?? key.replace(/_/g, " ");
    case "arrangement": return ARRANGEMENT_LABEL[key] ?? key;
    case "experience": return EXPERIENCE_LABEL[key] ?? key;
    case "application_status": return STAGE_LABEL[key] ?? key;
    default: return key;
  }
}
