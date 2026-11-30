"use client";

import { BrainCircuit, BriefcaseBusiness, FileText, Map as MapIcon, Mic, ShieldCheck, Sparkles } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect } from "react";

import { useAuth } from "@/components/auth";
import { LogoMark } from "@/components/logo";
import { LinkButton } from "@/components/ui";
import { useI18n, type MessageKey } from "@/i18n";

const FEATURES: { icon: typeof Mic; title: MessageKey; text: MessageKey }[] = [
  { icon: FileText, title: "landing.features.profileTitle", text: "landing.features.profileText" },
  { icon: Mic, title: "landing.features.voiceTitle", text: "landing.features.voiceText" },
  { icon: BrainCircuit, title: "landing.features.evalTitle", text: "landing.features.evalText" },
  { icon: BriefcaseBusiness, title: "landing.features.jobsTitle", text: "landing.features.jobsText" },
  { icon: MapIcon, title: "landing.features.roadmapTitle", text: "landing.features.roadmapText" },
  { icon: Sparkles, title: "landing.features.assistantTitle", text: "landing.features.assistantText" },
];

export function Landing() {
  const { t } = useI18n();
  const { user, loading } = useAuth();
  const router = useRouter();
  useEffect(() => {
    if (!loading && user) router.replace("/dashboard");
  }, [loading, user, router]);

  return (
    <div className="flex flex-col gap-14 py-4">
      <section className="grid items-center gap-10 md:grid-cols-[minmax(0,1fr)_auto]">
        <div className="flex min-w-0 flex-col gap-5">
          <p className="font-mono text-[11px] font-bold uppercase tracking-[0.08em] text-primary">{t("landing.eyebrow")}</p>
          <h1 className="max-w-2xl font-serif text-4xl font-medium leading-tight sm:text-5xl">{t("landing.title")}</h1>
          <p className="max-w-2xl text-base leading-relaxed text-muted-foreground">{t("landing.subtitle")}</p>
          <div className="flex flex-wrap gap-3">
            <LinkButton href="/register" size="lg">
              {t("landing.cta")}
            </LinkButton>
            <LinkButton href="/login" variant="outline" size="lg">
              {t("landing.secondary")}
            </LinkButton>
          </div>
          <p className="flex max-w-xl items-start gap-2 text-xs text-muted-foreground">
            <ShieldCheck size={16} aria-hidden className="mt-0.5 shrink-0 text-success" />
            {t("landing.privacy")}
          </p>
        </div>
        <div className="mx-auto rounded-xl border border-border bg-card p-6 shadow-workspace">
          <LogoMark size={176} title="Intervo" />
        </div>
      </section>
      <section>
        <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {FEATURES.map(({ icon: Icon, title, text }) => (
            <li key={title} className="rounded-lg border border-border bg-card p-5 shadow-sm">
              <Icon size={20} aria-hidden className="text-primary" />
              <h2 className="mt-3 font-serif text-lg font-medium">{t(title)}</h2>
              <p className="mt-1 text-sm text-muted-foreground">{t(text)}</p>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
