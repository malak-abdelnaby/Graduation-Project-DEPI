/**
 * Human-readable labels for codes the API returns.
 * Keep COMPETENCY_LABELS in sync with backend/app/questions/competencies.py.
 */

export const COMPETENCY_LABELS: Record<string, string> = {
  technical_knowledge: "Technical knowledge",
  problem_solving: "Problem solving",
  system_design: "System & solution design",
  communication: "Communication",
  teamwork: "Teamwork & collaboration",
  leadership: "Leadership & mentoring",
  ownership: "Ownership & initiative",
  adaptability: "Adaptability & learning",
  stakeholder_management: "Stakeholder management",
  product_thinking: "Product & user thinking",
};

export const QUESTION_TYPE_LABELS: Record<string, string> = {
  technical: "Technical",
  behavioral: "Behavioural",
  situational: "Situational",
  problem_solving: "Problem solving",
};

export const INTERVIEW_TYPE_LABELS: Record<string, string> = {
  technical: "Technical",
  behavioral: "Behavioural",
  mixed: "Mixed",
};

export const STATUS_LABELS: Record<string, string> = {
  draft: "Not started",
  in_progress: "In progress",
  completed: "Completed",
  abandoned: "Abandoned",
};

export const SENIORITY_LABELS: Record<string, string> = {
  intern: "Intern",
  junior: "Junior",
  mid: "Mid-level",
  senior: "Senior",
  lead: "Lead / Principal",
};

export function competencyLabel(key: string): string {
  return COMPETENCY_LABELS[key] ?? key;
}

export function formatDate(iso: string): string {
  return new Date(iso).toLocaleDateString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
  });
}
