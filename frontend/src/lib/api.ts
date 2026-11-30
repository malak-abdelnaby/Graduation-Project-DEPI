/**
 * The one place the frontend talks to the backend.
 *
 * Every call goes to /api/... on our own origin (proxied to FastAPI, see
 * src/app/api/[...path]/route.ts), sends cookies, and adds the CSRF header the backend
 * requires on state-changing requests. Errors come back in one standard shape and are
 * turned into an `ApiError` the UI can display.
 */

export type User = {
  id: string;
  email: string;
  display_name: string;
};

export type Seniority = "intern" | "junior" | "mid" | "senior" | "lead";

export type Profile = {
  display_name: string;
  target_role: string | null;
  seniority: Seniority | null;
  preferred_language?: AiLanguage;
};

export type AiLanguage = "en" | "ar" | "ar-EG";

type ErrorBody = {
  error?: {
    code?: string;
    message?: string;
    request_id?: string | null;
    details?: { field: string; issue: string }[];
  };
};

export class ApiError extends Error {
  constructor(
    public readonly status: number,
    public readonly code: string,
    message: string,
    public readonly fieldErrors: Record<string, string> = {},
    public readonly requestId: string | null = null,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

export async function toApiError(response: Response): Promise<ApiError> {
  let body: ErrorBody = {};
  try {
    body = (await response.json()) as ErrorBody;
  } catch {
    // Not JSON (e.g. a proxy error page). Fall through to the generic message.
  }
  const fieldErrors: Record<string, string> = {};
  for (const detail of body.error?.details ?? []) {
    if (detail.field && !fieldErrors[detail.field]) fieldErrors[detail.field] = detail.issue;
  }
  return new ApiError(
    response.status,
    body.error?.code ?? "unknown_error",
    body.error?.message ?? `Request failed (HTTP ${response.status}).`,
    fieldErrors,
    body.error?.request_id ?? null,
  );
}

export async function apiFetch<T>(
  path: string,
  options: { method?: string; body?: unknown; headers?: Record<string, string> } = {},
): Promise<T> {
  const method = options.method ?? "GET";
  const headers: Record<string, string> = { "X-Requested-With": "intervo", ...options.headers };
  const isForm = options.body instanceof FormData;
  // For FormData the browser sets Content-Type itself, including the multipart boundary.
  if (options.body !== undefined && !isForm) headers["Content-Type"] = "application/json";

  let body: BodyInit | undefined;
  if (isForm) body = options.body as FormData;
  else if (options.body !== undefined) body = JSON.stringify(options.body);

  let response: Response;
  try {
    response = await fetch(`/api${path}`, {
      method,
      headers,
      credentials: "same-origin",
      body,
    });
  } catch {
    throw new ApiError(0, "network_error", "Can't reach Intervo. Check your connection.");
  }
  if (!response.ok) throw await toApiError(response);
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

// ---------- CV ----------

export type RemotePreference = "remote" | "hybrid" | "onsite" | "flexible";

export type ExperienceEntry = {
  title: string;
  company?: string | null;
  start?: string | null;
  end?: string | null;
  location?: string | null;
  description?: string | null;
};

export type EducationEntry = {
  degree: string;
  institution?: string | null;
  field_of_study?: string | null;
  end_year?: number | null;
};

export type CvProfileData = {
  skills: string[];
  job_titles: string[];
  education: string[];
  projects: string[];
  years_experience: number | null;
  full_name?: string | null;
  summary?: string | null;
  soft_skills?: string[];
  other_skills?: string[];
  experience?: ExperienceEntry[];
  education_details?: EducationEntry[];
  certifications?: string[];
  languages?: string[];
  industries?: string[];
  achievements?: string[];
  career_interests?: string[];
  preferred_locations?: string[];
  remote_preference?: RemotePreference | null;
  seniority?: Seniority | null;
};

export type Confidence = "high" | "medium" | "low";
export type AnalysisStatus = "rules_only" | "ai_pending" | "ai_completed" | "ai_failed";

export type CvExtraction = CvProfileData & {
  sections_found: string[];
  notes: string[];
  years_experience_method: string | null;
  field_confidence?: Record<string, Confidence>;
  field_sources?: Record<string, "rules" | "ai" | "ai+rules" | "user">;
  analysis_status?: AnalysisStatus;
  ai_provider?: string | null;
  suggestions?: Record<string, unknown>;
};

export type Cv = {
  id: string;
  original_filename: string;
  file_type: "pdf" | "docx";
  size_bytes: number;
  uploaded_at: string;
  extraction_version: string;
  analysis_method?: string;
  language?: string | null;
  file_retained?: boolean;
  extracted: CvExtraction;
  reviewed: CvProfileData;
};

export type CareerPreferences = {
  target_roles: string[];
  target_role_key: string | null;
  locations: string[];
  remote_preference: RemotePreference | null;
  employment_types: ("full_time" | "part_time" | "contract" | "internship" | "freelance")[];
  industries: string[];
  interests: string[];
  desired_seniority: Seniority | null;
  salary_min: number | null;
  salary_currency: string | null;
  open_to_relocation: boolean;
};

export type CareerProfile = {
  display_name: string;
  preferred_language: AiLanguage;
  preferences: CareerPreferences;
  has_cv: boolean;
  cv: CvProfileData | null;
  completeness: number;
  completeness_items: { key: string; done: boolean; weight: number }[];
};

export type Capabilities = {
  ai: { provider: string; generative: boolean };
  speech: {
    stt: { available: boolean; engine: string; max_seconds: number };
    tts: { provider: "browser" | "piper"; server_languages: string[] };
    audio_stored: boolean;
  };
  languages: AiLanguage[];
};

export type SkillInfo = { name: string; category: string; category_label: string };

// ---------- Jobs ----------

export type JobAnalysis = {
  required_skills: string[];
  preferred_skills: string[];
  mentioned_skills: string[];
  responsibilities: string[];
  seniority: Seniority | null;
  seniority_evidence: string | null;
  min_years: number | null;
  competencies: string[];
  closest_role_key: string | null;
  closest_role_reason: string | null;
  notes: string[];
};

export type Job = {
  id: string;
  title: string;
  source: "pasted" | "predefined";
  role_key: string | null;
  description: string | null;
  analysis: JobAnalysis;
  analysis_version: string;
  created_at: string;
};

export type SkillMatch = {
  skill: string;
  importance: "required" | "preferred" | "mentioned";
  found_in_cv: boolean;
};

export type JobDetail = Job & {
  comparison: {
    has_cv: boolean;
    matches: SkillMatch[];
    required_found: number;
    required_total: number;
  };
};

export type Role = {
  key: string;
  title: string;
  summary: string;
  required_skills: string[];
  preferred_skills: string[];
  competencies: string[];
};

// ---------- Interviews ----------

export type InterviewType = "technical" | "behavioral" | "hr" | "mixed";
export type InterviewMode = "text" | "voice";
export type Difficulty = "easy" | "medium" | "hard" | "adaptive";
export type InterviewStatus = "draft" | "in_progress" | "completed" | "abandoned";

export type InterviewQuestion = {
  id: string;
  number: number;
  kind: "main" | "follow_up";
  parent_id: string | null;
  source: "bank" | "template" | "follow_up" | "ai_follow_up";
  question_type: string;
  text: string;
  competencies: string[];
  skills: string[];
  selection_reason: string;
  preface?: string | null;
  text_en?: string | null;
  answer: {
    id: string;
    text: string;
    submitted_at: string;
    evaluation_status: "pending" | "completed" | "failed";
    input_mode?: InterviewMode;
  } | null;
  reference_answer: string | null;
  rubric_points: { id: string; text: string }[] | null;
};

export type Progress = { main_answered: number; main_total: number; follow_ups: number };

export type Interview = {
  id: string;
  status: InterviewStatus;
  interview_type: InterviewType;
  mode: InterviewMode;
  language: AiLanguage;
  difficulty: Difficulty;
  duration_minutes: number | null;
  deadline: string | null;
  conversation: { role: "interviewer"; kind: "intro" | "closing"; text: string }[];
  ended_reason: string | null;
  translation: string | null;
  interviewer: "ai" | "rules";
  num_questions: number;
  seniority: Seniority | null;
  job_title: string;
  job_id: string | null;
  used_cv: boolean;
  bank_version: string | null;
  created_at: string;
  started_at: string | null;
  ended_at: string | null;
  progress: Progress;
  current_question: InterviewQuestion | null;
  questions: InterviewQuestion[];
};

export type InterviewSummary = {
  id: string;
  status: InterviewStatus;
  interview_type: InterviewType;
  mode?: InterviewMode;
  language?: AiLanguage;
  job_title: string;
  created_at: string;
  ended_at: string | null;
  progress: Progress;
};

export type InterviewConfig = {
  job_id: string;
  interview_type: InterviewType;
  num_questions?: number | null;
  duration_minutes?: number | null;
  seniority: Seniority | null;
  use_cv: boolean;
  mode?: InterviewMode;
  language?: AiLanguage;
  difficulty?: Difficulty;
};

export type AudioMetrics = {
  duration_seconds: number;
  speech_seconds: number;
  word_count: number;
  words_per_minute: number;
  pace: "slow" | "typical" | "fast";
  filler_count: number;
  fillers_per_100_words: number;
  top_fillers: string[];
  long_pauses: number;
  longest_pause_seconds: number;
  repeated_phrases: string[];
};

export type Transcription = {
  text: string;
  language: string | null;
  language_probability: number | null;
  duration_seconds: number;
  model: string;
  audio_metrics: AudioMetrics;
};

// ---------- Evaluation and reports (see docs/SCORING_AND_FEEDBACK.md) ----------

export type RubricPoint = {
  id: string;
  text: string;
  covered: boolean;
  matched_keyword: string | null;
};

export type CorrectnessLabel = "incorrect" | "partial" | "correct";

export type AnswerEvaluation = {
  methodology_version: string;
  // Layer 1: measured by fixed rules
  metrics: {
    word_count: number;
    sentence_count: number;
    rubric: { covered: number; total: number; ratio: number; points: RubricPoint[] };
    has_example: boolean;
    has_numbers: boolean;
  };
  // Layer 2: language analysis
  nlp: {
    relevance_to_question: { similarity: number; level: "high" | "medium" | "low" };
    similarity_to_reference: number | null;
    skills_mentioned: string[];
    question_skills_mentioned: string[];
  };
  // Layer 3: trained model (null when the question has no reference answer)
  ml: {
    label: CorrectnessLabel;
    probabilities: Record<CorrectnessLabel, number> | null;
    expected_correctness: number;
    method: "ml_prediction" | "heuristic_fallback";
    model_version: string;
  } | null;
  // Layer 4: generated text (mock provider for now)
  feedback: {
    assessment: string;
    strengths: string[];
    improvements: string[];
    example_answer: string | null;
    example_answer_source: "reference_answer" | "structure_template" | null;
    practice: string[];
    structure_tip: string | null;
  } | null;
  feedback_error: string | null;
  llm_provider: string;
  // Layer 5: AI rubric assessment (only with a local model)
  ai_assessment?: AiAssessment | null;
  ai_provider?: string | null;
};

export type AiDimension =
  | "technical_knowledge"
  | "technical_accuracy"
  | "communication"
  | "clarity"
  | "relevance"
  | "problem_solving"
  | "completeness"
  | "structure"
  | "role_suitability";

export type AiAssessment = {
  verdict: "correct" | "partially_correct" | "incorrect" | "not_applicable";
  scores: { dimension: AiDimension; score: number; evidence: string; justification: string }[];
  strengths: string[];
  weaknesses: string[];
  missing_points: string[];
  improved_answer: string;
  skill_gaps: string[];
};

export type QuestionReport = {
  question_id: string;
  number: number;
  kind: "main" | "follow_up";
  parent_id: string | null;
  question_type: string;
  text: string;
  competencies: string[];
  answer: string;
  reference_answer: string | null;
  final_rubric_coverage: number | null;
  evaluation: AnswerEvaluation | null;
  evaluation_status: "pending" | "completed" | "failed";
  input_mode?: InterviewMode;
  audio_metrics?: AudioMetrics | null;
};

export type Report = {
  interview_id: string;
  created_at: string;
  methodology_version: string;
  content: {
    job_title: string;
    interview_type: InterviewType;
    overview: {
      main_questions_answered: number;
      follow_ups_answered: number;
      rubric_coverage: number | null;
      technical_estimates: Partial<Record<CorrectnessLabel, number>>;
      ml_method: "ml_prediction" | "heuristic_fallback" | null;
    };
    competencies: { key: string; label: string; questions: number; rubric_coverage: number }[];
    strongest: string[];
    weakest: string[];
    recurring_gaps: string[];
    job_requirements: { addressed: string[]; not_discussed: string[] };
    summary: { summary: string; learning_priorities: string[]; next_practice: string[] } | null;
    summary_source: string;
    questions: QuestionReport[];
    methodology: {
      methodology_version: string;
      bank_version: string | null;
      model_versions: string[];
      llm_provider: string;
      limitations: string[];
    };
    mode?: InterviewMode;
    language?: AiLanguage;
    ended_reason?: string | null;
    ai_scores?: {
      available: boolean;
      provider: string | null;
      overall: number | null;
      dimensions: {
        key: AiDimension;
        score: number;
        answers: number;
        evidence: { question_number: number; quote: string }[];
      }[];
      reason_unavailable: "no_model" | "no_scores" | null;
    } | null;
    voice?: {
      answers: number;
      words_per_minute: number | null;
      pace: Record<string, number>;
      fillers_per_100_words: number | null;
      long_pauses: number;
      repeated_phrases: string[];
    } | null;
    skill_gaps?: {
      skill: string;
      source: "job_requirement_not_discussed" | "ai_assessment" | "weak_competency";
    }[];
    resources?: { title: string; url: string; type: string; skill: string }[];
    practice_exercises?: string[];
    readiness?: {
      level: "not_ready" | "developing" | "ready" | "strong";
      basis: "ai_rubric" | "measured";
    } | null;
    comparison?: {
      previous_interview_id: string;
      previous_date: string;
      metric: "ai_overall" | "rubric_coverage";
      previous: number;
      current: number;
      delta: number;
    } | null;
    incorrect_answers?: number[];
    incomplete_answers?: number[];
  };
};

export type ReportProcessing = { status: "processing"; evaluated: number; total: number };

export type TrendPoint = {
  interview_id: string;
  date: string;
  job_title: string;
  interview_type: InterviewType;
  value: number;
};

export type ProgressSummary = {
  methodology_version: string;
  model_version: string | null;
  counts: Record<InterviewStatus, number>;
  completed: number;
  excluded_sessions: number;
  coverage_trend: TrendPoint[]; // measured: key points covered per interview
  ml_trend: TrendPoint[]; // ML estimate: mean expected correctness of technical answers
  ai_trend?: TrendPoint[]; // AI rubric overall (0-100), current model only
  ai_dimensions?: { key: AiDimension; score: number; date: string }[];
  pending_reports?: number;
  competencies: {
    key: string;
    label: string;
    sessions: number;
    questions: number;
    average: number;
    latest: number | null;
  }[];
};


// ---------- Job recommendations and applications (ADR-0013) ----------

export type MatchBand = "strong" | "good" | "fair" | "low";

export type Match = {
  score: number;
  band: MatchBand;
  relevant: boolean;
  components: Record<string, number>;
  matching_skills: string[];
  missing_skills: string[];
  concerns: string[];
  cv_suggestions: { code: string; skill?: string }[];
  interview_prep: { code: string; skill?: string; title?: string }[];
};

export type ApplicationStatus = "recommended" | "saved" | "applied" | "interviewing" | "rejected" | "offer" | "archived";

export type Listing = {
  id: string;
  title: string;
  company: string;
  location: string;
  remote_type: "remote" | "hybrid" | "onsite" | "unknown";
  employment_type: string | null;
  seniority: string | null;
  description_excerpt: string;
  required_skills: string[];
  preferred_skills: string[];
  salary: { min: number | null; max: number | null; currency: string | null; period: string | null } | null;
  posted_at: string | null;
  url: string;
  apply_url: string | null;
  source_name: string;
  provider: string;
  also_on: string[];
  match: Match;
  application: { id: string; status: ApplicationStatus } | null;
};

export type ListingDetail = Listing & { description: string; min_years: number | null };

export type Recommendations = {
  items: Listing[];
  total: number;
  page: number;
  page_size: number;
  refreshing: boolean;
  needs_profile: boolean;
  queries: string[];
  facets: Record<string, Record<string, number>>;
};

export type ProviderStatus = {
  key: string;
  source_name: string;
  enabled: boolean;
  last_fetched_at: string | null;
  last_status: string | null;
  listings: number;
};

export type Application = {
  id: string;
  listing_id: string | null;
  job_target_id: string | null;
  status: ApplicationStatus;
  notes: string | null;
  snapshot: {
    title: string;
    company: string;
    location: string;
    remote_type: string;
    url: string;
    apply_url: string | null;
    source_name: string;
    posted_at: string | null;
    salary: Listing["salary"];
    required_skills: string[];
  };
  match: { score: number; band: MatchBand; matching_skills: string[]; missing_skills: string[]; concerns: string[] } | null;
  created_at: string;
  updated_at: string;
  status_changed_at: string;
  applied_at: string | null;
};

// ---------- Roadmap ----------

export type Milestone = {
  id: string;
  position: number;
  kind: "learn" | "practice" | "project" | "interview" | "reassess";
  title: string;
  description: string;
  skill: string | null;
  status: "todo" | "in_progress" | "done" | "skipped";
  effort_hours: number | null;
  depends_on: number[];
  resources: { title: string; url: string; type: string }[];
  exercises: string[];
  source: string;
  completed_at: string | null;
};

export type Roadmap = {
  id: string;
  target_role: string;
  role_key: string | null;
  goal: string;
  summary: string | null;
  language: string;
  readiness: {
    score: number;
    level: "early" | "developing" | "nearly_ready" | "ready";
    components: Record<string, number | null>;
    required_have: string[];
  };
  gaps: { skill: string; importance: "required" | "preferred" | "competency" | "interview_gap"; source: string }[];
  history: { date: string; score: number }[];
  generated_by: string;
  created_at: string;
  refreshed_at: string | null;
  progress: { done: number; total: number; percent: number };
  milestones: Milestone[];
  suggestions: { code: string; milestone_id?: string; skill?: string }[];
};

// ---------- Assistant ----------

export type AssistantAction = { type: string; href: string; label: string; confirm?: boolean };

export type AssistantMessage = {
  id: string;
  role: "user" | "assistant";
  content: string;
  actions: AssistantAction[];
  provider: string | null;
  created_at: string;
};

export type ConversationSummary = { id: string; title: string; language: AiLanguage; updated_at: string };
export type Conversation = ConversationSummary & { messages: AssistantMessage[] };

// ---------- Dashboard ----------

export type DashboardInsight = { code: string; tone: "success" | "warning" | "info"; [key: string]: unknown };

export type Dashboard = {
  profile: {
    display_name: string;
    completeness: number;
    missing: string[];
    has_cv: boolean;
    target_roles: string[];
    seniority: Seniority | null;
    years_experience: number | null;
    skills: string[];
    skills_total: number;
    experience_count: number;
    education: string[];
    certifications: string[];
    projects: string[];
  };
  readiness: { score: number; level: Roadmap["readiness"]["level"]; target_role: string; history: { date: string; score: number }[] } | null;
  interviews: {
    counts: Record<InterviewStatus, number>;
    recent: {
      id: string;
      job_title: string;
      status: InterviewStatus;
      interview_type: InterviewType;
      mode: InterviewMode;
      language: AiLanguage;
      created_at: string;
      ai_overall: number | null;
      rubric_coverage: number | null;
      readiness: string | null;
      has_report: boolean;
    }[];
    ai_trend: TrendPoint[];
    coverage_trend: TrendPoint[];
    ai_dimensions: { key: AiDimension; score: number; date: string }[];
    competencies: ProgressSummary["competencies"];
    pending_reports: number;
  };
  jobs: { applications: Partial<Record<ApplicationStatus, number>>; top: Listing[]; total_matches: number; refreshing: boolean; needs_profile: boolean };
  roadmap: {
    progress: { done: number; total: number };
    next: { id: string; title: string; kind: Milestone["kind"]; status: Milestone["status"]; skill: string | null }[];
    gaps: string[];
  } | null;
  insights: DashboardInsight[];
};

const enc = encodeURIComponent;

export const api = {
  register: (email: string, password: string, displayName: string) =>
    apiFetch<User>("/auth/register", {
      method: "POST",
      body: { email, password, display_name: displayName },
    }),
  login: (email: string, password: string) =>
    apiFetch<User>("/auth/login", { method: "POST", body: { email, password } }),
  logout: () => apiFetch<void>("/auth/logout", { method: "POST" }),
  me: () => apiFetch<User>("/auth/me"),
  changePassword: (currentPassword: string, newPassword: string) =>
    apiFetch<void>("/auth/change-password", {
      method: "POST",
      body: { current_password: currentPassword, new_password: newPassword },
    }),
  deleteAccount: (password: string) =>
    apiFetch<void>("/auth/account", { method: "DELETE", body: { password } }),
  getProfile: () => apiFetch<Profile>("/profile"),
  updateProfile: (profile: Profile) =>
    apiFetch<Profile>("/profile", { method: "PUT", body: profile }),

  getCv: () => apiFetch<Cv>("/cv"),
  uploadCv: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return apiFetch<Cv>("/cv", { method: "POST", body: form });
  },
  reviewCv: (data: CvProfileData) => apiFetch<Cv>("/cv/review", { method: "PUT", body: data }),
  deleteCv: () => apiFetch<void>("/cv", { method: "DELETE" }),
  listSkills: () => apiFetch<{ skills: SkillInfo[] }>("/skills"),

  listRoles: () => apiFetch<Role[]>("/roles"),
  listJobs: () => apiFetch<Job[]>("/jobs"),
  getJob: (id: string) => apiFetch<JobDetail>(`/jobs/${enc(id)}`),
  createJobFromRole: (roleKey: string) =>
    apiFetch<JobDetail>("/jobs", { method: "POST", body: { role_key: roleKey } }),
  createJobFromText: (title: string, description: string) =>
    apiFetch<JobDetail>("/jobs", { method: "POST", body: { title, description } }),
  deleteJob: (id: string) => apiFetch<void>(`/jobs/${enc(id)}`, { method: "DELETE" }),

  listInterviews: () => apiFetch<InterviewSummary[]>("/interviews"),
  getInterview: (id: string) => apiFetch<Interview>(`/interviews/${enc(id)}`),
  createInterview: (config: InterviewConfig) =>
    apiFetch<Interview>("/interviews", { method: "POST", body: config }),
  startInterview: (id: string) =>
    apiFetch<Interview>(`/interviews/${enc(id)}/start`, { method: "POST" }),
  submitAnswer: (id: string, questionId: string, text: string, idempotencyKey: string, inputMode: InterviewMode = "text") =>
    apiFetch<Interview>(`/interviews/${enc(id)}/answers`, {
      method: "POST",
      body: { question_id: questionId, text, input_mode: inputMode },
      headers: { "Idempotency-Key": idempotencyKey },
    }),
  abandonInterview: (id: string) =>
    apiFetch<Interview>(`/interviews/${enc(id)}/abandon`, { method: "POST" }),
  getReport: (id: string) => apiFetch<Report>(`/interviews/${enc(id)}/report`),
  getProgress: () => apiFetch<ProgressSummary>("/progress"),

  // ---- platform v2 ----
  getCapabilities: () => apiFetch<Capabilities>("/capabilities"),
  getCareerProfile: () => apiFetch<CareerProfile>("/career/profile"),
  updatePreferences: (prefs: CareerPreferences) =>
    apiFetch<CareerProfile>("/career/preferences", { method: "PUT", body: prefs }),
  updateLanguage: (language: AiLanguage) =>
    apiFetch<void>("/career/language", { method: "PUT", body: { preferred_language: language } }),

  transcribeAnswer: (interviewId: string, questionId: string, audio: Blob) => {
    const form = new FormData();
    form.append("question_id", questionId);
    form.append("audio", audio, "answer.webm");
    return apiFetch<Transcription>(`/interviews/${enc(interviewId)}/transcribe`, { method: "POST", body: form });
  },
  transcribe: (audio: Blob, language?: AiLanguage) => {
    const form = new FormData();
    if (language) form.append("language", language);
    form.append("audio", audio, "speech.webm");
    return apiFetch<Transcription>("/speech/transcribe", { method: "POST", body: form });
  },
  finishInterview: (id: string) => apiFetch<Interview>(`/interviews/${enc(id)}/finish`, { method: "POST" }),
  getReportOrStatus: (id: string) => apiFetch<Report | ReportProcessing>(`/interviews/${enc(id)}/report`),

  getRecommendations: (params: Record<string, string | number | undefined>) => {
    const query = new URLSearchParams();
    for (const [key, value] of Object.entries(params)) if (value !== undefined && value !== "") query.set(key, String(value));
    return apiFetch<Recommendations>(`/recommendations?${query.toString()}`);
  },
  refreshRecommendations: () => apiFetch<{ started: boolean }>("/recommendations/refresh", { method: "POST" }),
  getListing: (id: string) => apiFetch<ListingDetail>(`/recommendations/${enc(id)}`),
  getProviders: () => apiFetch<ProviderStatus[]>("/recommendations/providers"),
  listApplications: (status?: ApplicationStatus) =>
    apiFetch<{ items: Application[]; counts: Partial<Record<ApplicationStatus, number>> }>(`/applications${status ? `?status=${status}` : ""}`),
  trackListing: (listingId: string, status: ApplicationStatus = "saved") =>
    apiFetch<Application>("/applications", { method: "POST", body: { listing_id: listingId, status } }),
  updateApplication: (id: string, body: { status?: ApplicationStatus; notes?: string }) =>
    apiFetch<Application>(`/applications/${enc(id)}`, { method: "PATCH", body }),
  deleteApplication: (id: string) => apiFetch<void>(`/applications/${enc(id)}`, { method: "DELETE" }),
  prepareApplication: (id: string) => apiFetch<{ job_id: string }>(`/applications/${enc(id)}/prepare`, { method: "POST" }),

  getRoadmap: () => apiFetch<Roadmap>("/roadmap"),
  generateRoadmap: (body: { target_role?: string; role_key?: string }) => apiFetch<Roadmap>("/roadmap", { method: "POST", body }),
  refreshRoadmap: () => apiFetch<Roadmap>("/roadmap/refresh", { method: "POST" }),
  updateMilestone: (id: string, status: Milestone["status"]) =>
    apiFetch<Roadmap>(`/roadmap/milestones/${enc(id)}`, { method: "PATCH", body: { status } }),

  listConversations: () => apiFetch<ConversationSummary[]>("/assistant/conversations"),
  createConversation: (language?: AiLanguage) => apiFetch<Conversation>("/assistant/conversations", { method: "POST", body: { language } }),
  getConversation: (id: string) => apiFetch<Conversation>(`/assistant/conversations/${enc(id)}`),
  deleteConversation: (id: string) => apiFetch<void>(`/assistant/conversations/${enc(id)}`, { method: "DELETE" }),
  sendMessage: (id: string, body: { content: string; page?: string; entity_id?: string; language?: AiLanguage }) =>
    apiFetch<{ user_message: AssistantMessage; assistant_message: AssistantMessage }>(`/assistant/conversations/${enc(id)}/messages`, {
      method: "POST",
      body,
    }),

  getDashboard: () => apiFetch<Dashboard>("/dashboard"),
};
