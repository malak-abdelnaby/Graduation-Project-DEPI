"use client";

import { Briefcase, FileUp, GraduationCap, Plus, ShieldCheck, Sparkles, Trash2, X } from "lucide-react";
import { useCallback, useEffect, useRef, useState, type ChangeEvent, type ReactNode } from "react";

import {
  Alert,
  Badge,
  Button,
  Checkbox,
  ConfirmDialog,
  LoadingState,
  PageHeader,
  Panel,
  PanelTitle,
  ProgressBar,
  SelectField,
  TagInput,
  TextArea,
  TextField,
  useToast,
} from "@/components/ui";
import { useI18n, type MessageKey } from "@/i18n";
import {
  api,
  ApiError,
  type CareerPreferences,
  type CareerProfile,
  type Cv,
  type CvProfileData,
  type EducationEntry,
  type ExperienceEntry,
  type Role,
} from "@/lib/api";

const SENIORITIES = ["intern", "junior", "mid", "senior", "lead"] as const;
const REMOTE = ["remote", "hybrid", "onsite", "flexible"] as const;
const EMPLOYMENT = ["full_time", "part_time", "contract", "internship", "freelance"] as const;

function errorText(error: unknown, fallback: string): string {
  return error instanceof ApiError ? error.message : fallback;
}

/** "High confidence · AI + rules" next to a field label. */
function Provenance({ cv, field }: { cv: Cv | null; field: string }) {
  const { tx } = useI18n();
  const confidence = cv?.extracted.field_confidence?.[field];
  const source = cv?.extracted.field_sources?.[field];
  if (!confidence && !source) return null;
  const tone = confidence === "high" ? "success" : confidence === "medium" ? "info" : "warning";
  return (
    <span className="ms-2 inline-flex flex-wrap items-center gap-1 align-middle">
      {confidence && <Badge tone={tone}>{tx(`profile.confidence.${confidence}`)}</Badge>}
      {source && <Badge>{tx(`profile.source.${source}`)}</Badge>}
    </span>
  );
}

function FieldLabel({ label, cv, field }: { label: string; cv: Cv | null; field: string }) {
  return (
    <span>
      {label}
      <Provenance cv={cv} field={field} />
    </span>
  );
}

function UploadPanel({ cv, onUploaded, onDeleted }: { cv: Cv | null; onUploaded: (cv: Cv) => void; onDeleted: () => void }) {
  const { t } = useI18n();
  const { notify } = useToast();
  const inputRef = useRef<HTMLInputElement>(null);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [confirmDelete, setConfirmDelete] = useState(false);

  async function onChange(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    setUploading(true);
    setError(null);
    try {
      onUploaded(await api.uploadCv(file));
    } catch (e) {
      setError(errorText(e, t("common.errorGeneric")));
    } finally {
      setUploading(false);
    }
  }

  async function remove() {
    try {
      await api.deleteCv();
      setConfirmDelete(false);
      notify(t("common.saved"));
      onDeleted();
    } catch (e) {
      setError(errorText(e, t("common.errorGeneric")));
    }
  }

  return (
    <Panel>
      <PanelTitle icon={<FileUp size={14} />}>{t("profile.uploadTitle")}</PanelTitle>
      <p className="text-sm text-muted-foreground">{t("profile.uploadHint")}</p>
      {cv && (
        <p className="mt-3 flex items-center gap-2 text-sm">
          <ShieldCheck size={15} aria-hidden className="text-success" />
          <bdi className="font-medium">{cv.original_filename}</bdi>
          <span className="text-xs text-muted-foreground">· {cv.file_retained ? t("profile.fileKept") : t("profile.fileNotKept")}</span>
        </p>
      )}
      {error && <Alert className="mt-3">{error}</Alert>}
      <input ref={inputRef} type="file" accept=".pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document" className="sr-only" onChange={onChange} tabIndex={-1} aria-hidden />
      <div className="mt-4 flex flex-wrap gap-2">
        <Button onClick={() => inputRef.current?.click()} loading={uploading}>
          <FileUp size={16} aria-hidden />
          {uploading ? t("profile.uploading") : cv ? t("profile.replaceButton") : t("profile.uploadButton")}
        </Button>
        {cv && (
          <Button variant="outline" onClick={() => setConfirmDelete(true)} className="text-destructive">
            <Trash2 size={16} aria-hidden /> {t("profile.deleteCv")}
          </Button>
        )}
      </div>
      <ConfirmDialog
        open={confirmDelete}
        title={t("profile.deleteCv")}
        message={t("profile.deleteConfirm")}
        confirmLabel={t("common.delete")}
        cancelLabel={t("common.cancel")}
        destructive
        onConfirm={remove}
        onCancel={() => setConfirmDelete(false)}
      />
    </Panel>
  );
}

function SkillPicker({ skills, catalog, onChange }: { skills: string[]; catalog: string[]; onChange: (skills: string[]) => void }) {
  const { t } = useI18n();
  const [draft, setDraft] = useState("");
  function add() {
    const match = catalog.find((s) => s.toLowerCase() === draft.trim().toLowerCase());
    if (match && !skills.includes(match)) onChange([...skills, match]);
    setDraft("");
  }
  return (
    <div>
      <ul className="flex flex-wrap gap-1.5">
        {skills.map((s) => (
          <li key={s} className="inline-flex items-center gap-1 rounded-md border border-primary/25 bg-primary-soft px-2 py-1 text-xs font-medium text-primary">
            <bdi>{s}</bdi>
            <button type="button" aria-label={t("profile.removeItem", { item: s })} onClick={() => onChange(skills.filter((x) => x !== s))} className="rounded-sm hover:text-destructive">
              <X size={12} aria-hidden />
            </button>
          </li>
        ))}
      </ul>
      <div className="mt-2 flex gap-2">
        <input
          aria-label={t("profile.addSkill")}
          list="skill-catalog"
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") {
              e.preventDefault();
              add();
            }
          }}
          placeholder={t("profile.addSkill")}
          className="h-9 w-full min-w-0 rounded-md border border-input bg-card px-3 text-sm"
        />
        <datalist id="skill-catalog">
          {catalog.map((s) => (
            <option key={s} value={s} />
          ))}
        </datalist>
        <Button size="sm" variant="outline" onClick={add}>
          <Plus size={14} aria-hidden /> {t("profile.addItem")}
        </Button>
      </div>
      <p className="mt-1 text-xs text-muted-foreground">{t("profile.fields.skillsHint")}</p>
    </div>
  );
}

function ExperienceEditor({ items, onChange }: { items: ExperienceEntry[]; onChange: (items: ExperienceEntry[]) => void }) {
  const { t } = useI18n();
  const update = (i: number, patch: Partial<ExperienceEntry>) => onChange(items.map((e, j) => (j === i ? { ...e, ...patch } : e)));
  return (
    <div className="space-y-3">
      {items.map((e, i) => (
        <div key={i} className="grid gap-2 rounded-md border border-border p-3 sm:grid-cols-[2fr_2fr_1fr_1fr_auto]">
          <TextField label={t("profile.fields.title")} value={e.title} onChange={(ev) => update(i, { title: ev.target.value })} />
          <TextField label={t("profile.fields.company")} value={e.company ?? ""} onChange={(ev) => update(i, { company: ev.target.value || null })} />
          <TextField label={t("profile.fields.start")} value={e.start ?? ""} onChange={(ev) => update(i, { start: ev.target.value || null })} dir="ltr" placeholder="2021-03" />
          <TextField label={t("profile.fields.end")} value={e.end ?? ""} onChange={(ev) => update(i, { end: ev.target.value || null })} dir="ltr" placeholder="present" />
          <Button variant="ghost" size="icon" className="self-end" aria-label={t("profile.removeItem", { item: e.title || "#" + (i + 1) })} onClick={() => onChange(items.filter((_, j) => j !== i))}>
            <Trash2 size={16} aria-hidden />
          </Button>
        </div>
      ))}
      <Button size="sm" variant="outline" onClick={() => onChange([...items, { title: "" }])}>
        <Plus size={14} aria-hidden /> {t("profile.addExperience")}
      </Button>
    </div>
  );
}

function EducationEditor({ items, onChange }: { items: EducationEntry[]; onChange: (items: EducationEntry[]) => void }) {
  const { t } = useI18n();
  const update = (i: number, patch: Partial<EducationEntry>) => onChange(items.map((e, j) => (j === i ? { ...e, ...patch } : e)));
  return (
    <div className="space-y-3">
      {items.map((e, i) => (
        <div key={i} className="grid gap-2 rounded-md border border-border p-3 sm:grid-cols-[2fr_2fr_1fr_auto]">
          <TextField label={t("profile.fields.degree")} value={e.degree} onChange={(ev) => update(i, { degree: ev.target.value })} />
          <TextField label={t("profile.fields.institution")} value={e.institution ?? ""} onChange={(ev) => update(i, { institution: ev.target.value || null })} />
          <TextField label={t("profile.fields.endYear")} type="number" value={e.end_year ?? ""} onChange={(ev) => update(i, { end_year: ev.target.value ? Number(ev.target.value) : null })} dir="ltr" />
          <Button variant="ghost" size="icon" className="self-end" aria-label={t("profile.removeItem", { item: e.degree || "#" + (i + 1) })} onClick={() => onChange(items.filter((_, j) => j !== i))}>
            <Trash2 size={16} aria-hidden />
          </Button>
        </div>
      ))}
      <Button size="sm" variant="outline" onClick={() => onChange([...items, { degree: "" }])}>
        <Plus size={14} aria-hidden /> {t("profile.addEducation")}
      </Button>
    </div>
  );
}

function ReviewForm({ cv, catalog, onSaved }: { cv: Cv; catalog: string[]; onSaved: (cv: Cv) => void }) {
  const { t, tx } = useI18n();
  const { notify } = useToast();
  const [data, setData] = useState<CvProfileData>(cv.reviewed);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const set = <K extends keyof CvProfileData>(key: K, value: CvProfileData[K]) => setData((d) => ({ ...d, [key]: value }));
  const removeLabel = (item: string) => t("profile.removeItem", { item });

  async function save() {
    setSaving(true);
    setError(null);
    try {
      const cleaned: CvProfileData = {
        ...data,
        experience: (data.experience ?? []).filter((e) => e.title.trim()),
        education_details: (data.education_details ?? []).filter((e) => e.degree.trim()),
      };
      onSaved(await api.reviewCv(cleaned));
      notify(t("profile.reviewSaved"));
    } catch (e) {
      setError(errorText(e, t("common.errorGeneric")));
    } finally {
      setSaving(false);
    }
  }

  const tags = (key: "other_skills" | "soft_skills" | "job_titles" | "projects" | "certifications" | "languages" | "industries" | "achievements" | "career_interests" | "preferred_locations" | "education", label: MessageKey) => (
    <TagInput
      label={<FieldLabel label={t(label)} cv={cv} field={key} />}
      values={(data[key] as string[] | undefined) ?? []}
      onChange={(v) => set(key, v)}
      addLabel={t("profile.addItem")}
      removeLabel={removeLabel}
    />
  );

  return (
    <Panel>
      <h2 className="font-serif text-xl font-medium">{t("profile.reviewTitle")}</h2>
      <p className="mt-1 text-sm text-muted-foreground">{t("profile.reviewHint")}</p>
      {cv.extracted.suggestions && Object.keys(cv.extracted.suggestions).length > 0 && (
        <Alert tone="info" className="mt-4" title={t("profile.suggestions")}>
          <ul className="list-disc ps-5 text-xs">
            {Object.entries(cv.extracted.suggestions).map(([k, v]) => (
              <li key={k}>
                <strong>{k}</strong>: {Array.isArray(v) ? (v as unknown[]).map((x) => (typeof x === "string" ? x : (x as { title?: string; degree?: string }).title ?? (x as { degree?: string }).degree)).join(", ") : String(v)}
              </li>
            ))}
          </ul>
        </Alert>
      )}
      {error && <Alert className="mt-4">{error}</Alert>}

      <div className="mt-6 grid gap-5 md:grid-cols-2">
        <TextField label={<FieldLabel label={t("profile.fields.fullName")} cv={cv} field="full_name" />} value={data.full_name ?? ""} onChange={(e) => set("full_name", e.target.value || null)} />
        <TextField label={<FieldLabel label={t("profile.fields.years")} cv={cv} field="years_experience" />} type="number" min={0} max={60} step={0.5} value={data.years_experience ?? ""} onChange={(e) => set("years_experience", e.target.value ? Number(e.target.value) : null)} dir="ltr" />
        <TextArea className="md:col-span-2" label={<FieldLabel label={t("profile.fields.summary")} cv={cv} field="summary" />} value={data.summary ?? ""} onChange={(e) => set("summary", e.target.value || null)} rows={3} maxLength={1200} />
        <SelectField
          label={<FieldLabel label={t("profile.fields.seniority")} cv={cv} field="seniority" />}
          value={data.seniority ?? ""}
          onChange={(e) => set("seniority", (e.target.value || null) as CvProfileData["seniority"])}
          options={[{ value: "", label: "—" }, ...SENIORITIES.map((s) => ({ value: s, label: tx(`options.seniority.${s}`) }))]}
        />
        <SelectField
          label={<FieldLabel label={t("profile.fields.remote")} cv={cv} field="remote_preference" />}
          value={data.remote_preference ?? ""}
          onChange={(e) => set("remote_preference", (e.target.value || null) as CvProfileData["remote_preference"])}
          options={[{ value: "", label: "—" }, ...REMOTE.map((s) => ({ value: s, label: tx(`options.remote.${s}`) }))]}
        />
      </div>

      <Section label={<FieldLabel label={t("profile.fields.skills")} cv={cv} field="skills" />}>
        <SkillPicker skills={data.skills} catalog={catalog} onChange={(v) => set("skills", v)} />
      </Section>
      <div className="mt-5 grid gap-5 md:grid-cols-2">
        {tags("other_skills", "profile.fields.otherSkills")}
        {tags("soft_skills", "profile.fields.softSkills")}
      </div>

      <Section label={<span className="inline-flex items-center gap-2"><Briefcase size={15} aria-hidden /> <FieldLabel label={t("profile.fields.experience")} cv={cv} field="experience" /></span>}>
        <ExperienceEditor items={data.experience ?? []} onChange={(v) => set("experience", v)} />
        <div className="mt-4">{tags("job_titles", "profile.fields.jobTitles")}</div>
      </Section>

      <Section label={<span className="inline-flex items-center gap-2"><GraduationCap size={15} aria-hidden /> <FieldLabel label={t("profile.fields.education")} cv={cv} field="education_details" /></span>}>
        <EducationEditor items={data.education_details ?? []} onChange={(v) => set("education_details", v)} />
        <div className="mt-4">{tags("education", "profile.fields.education")}</div>
      </Section>

      <div className="mt-6 grid gap-5 md:grid-cols-2">
        {tags("projects", "profile.fields.projects")}
        {tags("certifications", "profile.fields.certifications")}
        {tags("languages", "profile.fields.languages")}
        {tags("achievements", "profile.fields.achievements")}
        {tags("industries", "profile.fields.industries")}
        {tags("career_interests", "profile.fields.interests")}
        {tags("preferred_locations", "profile.fields.locations")}
      </div>

      {cv.extracted.notes.length > 0 && (
        <details className="mt-6 text-sm">
          <summary className="cursor-pointer text-muted-foreground">{t("profile.notes")}</summary>
          <ul className="mt-2 list-disc ps-5 text-xs text-muted-foreground">
            {cv.extracted.notes.map((n) => (
              <li key={n}>{n}</li>
            ))}
          </ul>
        </details>
      )}
      <div className="mt-6 flex justify-end">
        <Button onClick={save} loading={saving}>
          {saving ? t("common.saving") : t("profile.saveReview")}
        </Button>
      </div>
    </Panel>
  );
}

function Section({ label, children }: { label: ReactNode; children: ReactNode }) {
  return (
    <div className="mt-6 border-t border-border pt-5">
      <p className="mb-3 text-xs font-medium text-muted-foreground">{label}</p>
      {children}
    </div>
  );
}

function PreferencesPanel({ profile, roles, onSaved }: { profile: CareerProfile; roles: Role[]; onSaved: (p: CareerProfile) => void }) {
  const { t, tx } = useI18n();
  const { notify } = useToast();
  const [prefs, setPrefs] = useState<CareerPreferences>(profile.preferences);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const set = <K extends keyof CareerPreferences>(key: K, value: CareerPreferences[K]) => setPrefs((p) => ({ ...p, [key]: value }));

  async function save() {
    setSaving(true);
    setError(null);
    try {
      onSaved(await api.updatePreferences(prefs));
      notify(t("profile.preferencesSaved"));
    } catch (e) {
      setError(errorText(e, t("common.errorGeneric")));
    } finally {
      setSaving(false);
    }
  }

  return (
    <Panel>
      <PanelTitle icon={<Sparkles size={14} />}>{t("profile.preferencesTitle")}</PanelTitle>
      <p className="text-sm text-muted-foreground">{t("profile.preferencesHint")}</p>
      {error && <Alert className="mt-3">{error}</Alert>}
      <div className="mt-4 space-y-4">
        <TagInput label={t("profile.targetRoles")} values={prefs.target_roles} onChange={(v) => set("target_roles", v)} addLabel={t("profile.addItem")} removeLabel={(item) => t("profile.removeItem", { item })} max={5} suggestions={roles.map((r) => r.title)} />
        <SelectField
          label={t("profile.targetRolePredefined")}
          value={prefs.target_role_key ?? ""}
          onChange={(e) => set("target_role_key", e.target.value || null)}
          options={[{ value: "", label: "—" }, ...roles.map((r) => ({ value: r.key, label: r.title }))]}
        />
        <TagInput label={t("profile.fields.locations")} values={prefs.locations} onChange={(v) => set("locations", v)} addLabel={t("profile.addItem")} removeLabel={(item) => t("profile.removeItem", { item })} />
        <div className="grid gap-4 sm:grid-cols-2">
          <SelectField
            label={t("profile.fields.remote")}
            value={prefs.remote_preference ?? ""}
            onChange={(e) => set("remote_preference", (e.target.value || null) as CareerPreferences["remote_preference"])}
            options={[{ value: "", label: "—" }, ...REMOTE.map((s) => ({ value: s, label: tx(`options.remote.${s}`) }))]}
          />
          <SelectField
            label={t("profile.fields.seniority")}
            value={prefs.desired_seniority ?? ""}
            onChange={(e) => set("desired_seniority", (e.target.value || null) as CareerPreferences["desired_seniority"])}
            options={[{ value: "", label: "—" }, ...SENIORITIES.map((s) => ({ value: s, label: tx(`options.seniority.${s}`) }))]}
          />
        </div>
        <fieldset>
          <legend className="mb-2 text-xs font-medium text-muted-foreground">{t("profile.employmentTypes")}</legend>
          <div className="flex flex-wrap gap-x-4 gap-y-2">
            {EMPLOYMENT.map((e) => (
              <Checkbox
                key={e}
                label={tx(`options.employment.${e}`)}
                checked={prefs.employment_types.includes(e)}
                onChange={(ev) => set("employment_types", ev.target.checked ? [...prefs.employment_types, e] : prefs.employment_types.filter((x) => x !== e))}
              />
            ))}
          </div>
        </fieldset>
        <div className="grid gap-4 sm:grid-cols-2">
          <TextField label={t("profile.salaryMin")} type="number" min={0} value={prefs.salary_min ?? ""} onChange={(e) => set("salary_min", e.target.value ? Number(e.target.value) : null)} dir="ltr" />
          <TextField label={t("profile.currency")} value={prefs.salary_currency ?? ""} maxLength={3} onChange={(e) => set("salary_currency", e.target.value.toUpperCase() || null)} dir="ltr" />
        </div>
        <TagInput label={t("profile.fields.interests")} values={prefs.interests} onChange={(v) => set("interests", v)} addLabel={t("profile.addItem")} removeLabel={(item) => t("profile.removeItem", { item })} />
        <Checkbox label={t("profile.relocation")} checked={prefs.open_to_relocation} onChange={(e) => set("open_to_relocation", e.target.checked)} />
      </div>
      <div className="mt-5 flex justify-end">
        <Button onClick={save} loading={saving}>
          {t("profile.savePreferences")}
        </Button>
      </div>
    </Panel>
  );
}

function Completeness({ profile }: { profile: CareerProfile }) {
  const { t, tx } = useI18n();
  return (
    <Panel>
      <PanelTitle>{t("profile.completenessTitle")}</PanelTitle>
      <ProgressBar value={profile.completeness} label={t("profile.completenessTitle")} showValue tone={profile.completeness >= 70 ? "success" : "warning"} />
      <ul className="mt-4 space-y-1.5 text-sm">
        {profile.completeness_items.map((item) => (
          <li key={item.key} className="flex items-center gap-2">
            <span aria-hidden className={item.done ? "text-success" : "text-muted-foreground"}>
              {item.done ? "●" : "○"}
            </span>
            <span className={item.done ? "" : "text-muted-foreground"}>{tx(`profile.completenessItems.${item.key}`)}</span>
          </li>
        ))}
      </ul>
    </Panel>
  );
}

export function CvManager() {
  const { t, tx } = useI18n();
  const [cv, setCv] = useState<Cv | null | undefined>(undefined);
  const [profile, setProfile] = useState<CareerProfile | null>(null);
  const [catalog, setCatalog] = useState<string[]>([]);
  const [roles, setRoles] = useState<Role[]>([]);
  const [error, setError] = useState<string | null>(null);

  const loadProfile = useCallback(() => api.getCareerProfile().then(setProfile).catch(() => undefined), []);
  useEffect(() => {
    api
      .getCv()
      .then(setCv)
      .catch((e) => (e instanceof ApiError && e.status === 404 ? setCv(null) : setError(errorText(e, t("common.errorGeneric")))));
    api.listSkills().then((r) => setCatalog(r.skills.map((s) => s.name))).catch(() => undefined);
    api.listRoles().then(setRoles).catch(() => undefined);
    loadProfile();
  }, [loadProfile, t]);

  // While the local AI model enriches the CV in the background, poll for the result.
  useEffect(() => {
    if (cv?.extracted.analysis_status !== "ai_pending") return;
    const timer = window.setInterval(() => {
      api
        .getCv()
        .then((next) => {
          if (next.extracted.analysis_status !== "ai_pending") {
            setCv(next);
            loadProfile();
          }
        })
        .catch(() => undefined);
    }, 3000);
    return () => window.clearInterval(timer);
  }, [cv, loadProfile]);

  const status = cv?.extracted.analysis_status ?? "rules_only";
  return (
    <div className="flex flex-col gap-6">
      <PageHeader eyebrow={t("profile.eyebrow")} title={t("profile.title")} description={t("profile.subtitle")} />
      {error && <Alert>{error}</Alert>}
      {cv === undefined ? (
        <LoadingState label={t("common.loading")} />
      ) : (
        <div className="grid gap-6 xl:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
          <div className="flex min-w-0 flex-col gap-6">
            <UploadPanel cv={cv} onUploaded={(next) => { setCv(next); loadProfile(); }} onDeleted={() => { setCv(null); loadProfile(); }} />
            {cv && (
              <Alert tone={status === "ai_completed" ? "success" : status === "ai_failed" ? "warning" : "info"}>
                {tx(`profile.analysis.${status}`)}
              </Alert>
            )}
            {cv && <ReviewForm key={`${cv.id}-${cv.uploaded_at}-${status}`} cv={cv} catalog={catalog} onSaved={(next) => { setCv(next); loadProfile(); }} />}
          </div>
          <div className="flex min-w-0 flex-col gap-6">
            {profile && <Completeness profile={profile} />}
            {profile && <PreferencesPanel profile={profile} roles={roles} onSaved={setProfile} />}
          </div>
        </div>
      )}
    </div>
  );
}
