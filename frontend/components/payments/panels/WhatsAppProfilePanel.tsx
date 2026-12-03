"use client";

// 2026-12-02: WhatsApp Settings > Business Profile. What a parent sees when
// they tap MathPath in WhatsApp: the picture (the MathPath logo) and the
// About line saying replies here are not read, with the centre number.
// A reply still gets the automatic answer pointing to the centre.

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, ImageUp, Loader2, UserRound } from "lucide-react";
import { useEffect, useState } from "react";

import { Panel } from "@/components/payments/panels/WhatsAppShared";
import { FieldLabel, InlineError } from "@/components/payments/PaymentsUi";
import { getWhatsAppProfile, saveWhatsAppProfile, setWhatsAppLogo, type WhatsAppProfile } from "@/lib/api/whatsapp";

const KEY = ["admin", "whatsapp", "profile"];
const MAX_ABOUT = 139;

export function WhatsAppProfilePanel() {
  const queryClient = useQueryClient();
  const query = useQuery({ queryKey: KEY, queryFn: getWhatsAppProfile });
  const [form, setForm] = useState({ about: "", address: "", email: "", website: "" });
  const [saved, setSaved] = useState<"logo" | "details" | null>(null);

  useEffect(() => {
    const data = query.data;
    if (!data) return;
    const current = data.profile;
    setForm({
      about: current?.about || data.suggested.about,
      address: current?.address || data.suggested.address,
      email: current?.email || data.suggested.email,
      website: current?.website || data.suggested.website,
    });
  }, [query.data]);

  const onDone = (kind: "logo" | "details") => (data: WhatsAppProfile) => {
    queryClient.setQueryData(KEY, data);
    setSaved(kind);
    window.setTimeout(() => setSaved(null), 2500);
  };
  const logo = useMutation({ mutationFn: setWhatsAppLogo, onSuccess: onDone("logo") });
  const details = useMutation({ mutationFn: () => saveWhatsAppProfile(form), onSuccess: onDone("details") });

  const data = query.data;
  const picture = data?.profile?.pictureUrl;
  return (
    <Panel
      icon={<UserRound size={14} />}
      kicker="What Parents See"
      title="Business Profile"
      description="The picture and About line parents see when they tap MathPath in WhatsApp. Replies get an automatic answer pointing them to the centre."
    >
      {query.isLoading ? (
        <p className="text-sm font-semibold text-slate-500"><Loader2 size={15} className="mr-1 inline animate-spin" />Asking Meta for the profile...</p>
      ) : (
        <div className="grid gap-6 lg:grid-cols-[248px_minmax(0,1fr)]">
          <div className="grid content-start justify-items-center gap-3 rounded-2xl border border-slate-200 bg-white/70 p-4 text-center dark:border-slate-800 dark:bg-slate-950/50">
            {picture ? (
              // eslint-disable-next-line @next/next/no-img-element -- Meta's own picture link
              <img src={picture} alt="WhatsApp profile picture" width={120} height={120} className="h-[120px] w-[120px] rounded-full border border-slate-200 bg-white object-cover dark:border-slate-700" />
            ) : (
              <div className="grid h-[120px] w-[120px] place-items-center rounded-full border border-dashed border-slate-300 text-xs font-bold text-slate-400 dark:border-slate-700">No picture</div>
            )}
            <button type="button" className="math-button-secondary w-full justify-center whitespace-nowrap px-3" disabled={!data?.ready || logo.isPending} onClick={() => logo.mutate()}>
              {logo.isPending ? <Loader2 size={16} className="animate-spin" /> : <ImageUp size={16} />}Use MathPath Logo
            </button>
            {saved === "logo" ? <span role="status" className="inline-flex items-center gap-1 text-xs font-black text-emerald-700 dark:text-emerald-300"><Check size={14} />Picture set</span> : null}
            <p className="text-xs font-semibold text-slate-500 dark:text-slate-400">A square copy of the logo on white, so WhatsApp&apos;s round crop keeps all of it. Phones may take a while to show a new picture.</p>
            <InlineError error={logo.error} />
          </div>
          <form className="grid min-w-0 content-start gap-4" onSubmit={(event) => { event.preventDefault(); details.mutate(); }}>
            {data?.error ? <p className="rounded-xl bg-amber-50 px-3 py-2 text-sm font-bold text-amber-800 dark:bg-amber-950/30 dark:text-amber-200">{data.error}</p> : null}
            <label className="min-w-0">
              <FieldLabel hint={`${form.about.length} of ${MAX_ABOUT}`}>About</FieldLabel>
              <textarea className="math-input min-h-[72px] py-2" maxLength={MAX_ABOUT} value={form.about} onChange={(event) => setForm({ ...form, about: event.target.value })} />
            </label>
            <label className="min-w-0">
              <FieldLabel>Address</FieldLabel>
              <textarea className="math-input min-h-[72px] py-2" maxLength={256} value={form.address} onChange={(event) => setForm({ ...form, address: event.target.value })} />
            </label>
            <div className="grid gap-4 sm:grid-cols-2">
              <label className="min-w-0">
                <FieldLabel>Email</FieldLabel>
                <input className="math-input" value={form.email} onChange={(event) => setForm({ ...form, email: event.target.value })} />
              </label>
              <label className="min-w-0">
                <FieldLabel hint="optional">Website</FieldLabel>
                <input className="math-input" value={form.website} onChange={(event) => setForm({ ...form, website: event.target.value })} placeholder="https://mathpath.in" />
              </label>
            </div>
            <div className="flex flex-wrap items-center justify-end gap-3">
              {saved === "details" ? <span role="status" className="inline-flex items-center gap-1 text-sm font-black text-emerald-700 dark:text-emerald-300"><Check size={15} />Saved</span> : null}
              <button type="submit" className="math-button-primary" disabled={!data?.ready || details.isPending || !form.about.trim()}>
                {details.isPending ? <Loader2 size={17} className="animate-spin" /> : <Check size={17} />}Save Profile
              </button>
            </div>
            <InlineError error={details.error} />
          </form>
        </div>
      )}
    </Panel>
  );
}
