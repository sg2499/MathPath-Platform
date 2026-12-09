"use client";

/* 2026-10-18 (Rewards, Part 3): Users › Rewards for admins.
   Plan: `claude/mathpath-rewards-plan-oct18.md`.

   To Prepare (with the shopping list), Hand Over (by pickup code or name),
   History (with an Excel export), the Catalogue (add rewards, photos, price,
   stock, order, on and off) and every student's coins. Admin lists follow the
   Show Demo switch; the shopping list and the tiles count real students only.
   2026-12-09 (coins by progress): Coin Rules, every number students earn by,
   the level each reward tier opens at, and the budget the coins add up to;
   each reward has a tier. Scan and plan:
   `claude/mathpath-coins-rewards-scan-dec9.md`.
   Styles: the "rewards" block in app/admin/admin-elevate.css. */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowDown,
  ArrowUp,
  Check,
  ClipboardList,
  Coins,
  Download,
  Gift,
  HandCoins,
  History,
  ImagePlus,
  Loader2,
  PackageCheck,
  Pencil,
  Plus,
  Power,
  RotateCcw,
  Search,
  ShoppingBag,
  SlidersHorizontal,
  Ticket,
  X,
} from "lucide-react";
import { useSearchParams } from "next/navigation";
import type { ReactNode } from "react";
import { useEffect, useMemo, useRef, useState } from "react";

import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { ProfileAvatar } from "@/components/common/ProfileAvatar";
import { PaymentsDialog } from "@/components/payments/PaymentsUi";
import { apiErrorMessage } from "@/lib/api";
import { saveBlob } from "@/lib/api/payments";
import {
  createRewardItem,
  downloadRewardOrders,
  findRewardCode,
  getAdminRewardItems,
  getCoinRules,
  getRewardBudget,
  saveCoinRules,
  getAdminRewardOrders,
  getCoinStudents,
  getRewardSummary,
  getShoppingList,
  getStudentCoinHistory,
  markRewardCollected,
  markRewardsReady,
  rejectReward,
  reorderRewardItems,
  updateRewardItem,
  uploadRewardPhoto,
  type AdminRewardItem,
  type AdminRewardOrder,
  type CoinEntry,
  type CoinRules,
  type CoinRulesPayload,
  type CoinStudent,
  type OrderFilters,
  type RewardOrder,
  type RewardPerson,
  type RewardStatus,
  rewardPhotoSrc,
} from "@/lib/api/rewards";
import { Plural } from "@/lib/plural";

type Tab = "prepare" | "handover" | "history" | "catalogue" | "coins" | "rules";
const TABS: Tab[] = ["prepare", "handover", "history", "catalogue", "coins", "rules"];
const KEY = ["admin", "rewards"] as const;
const Coins_ = (Value: number) => Math.round(Value).toLocaleString("en-IN");
const Rupees = (Value: number) => `₹${Math.round(Value).toLocaleString("en-IN")}`;

/** The tier a reward starts in from its price (coin_rules.TierForPrice on the server). */
function TierForPrice(Price: number) {
  return Price <= 2800 ? 1 : Price <= 3900 ? 2 : Price <= 5300 ? 3 : 4;
}

/** "From the start", "From PM-L3 or IM-L1". */
function TierOpens(Tier: number, Rules?: CoinRules | null) {
  if (Tier <= 1) return "Open from the start";
  const Gates = Rules ? (Rules[`tier${Tier}From` as keyof CoinRules] as string[]) : [];
  return Gates?.length ? `Opens at ${Gates.join(" or ")}` : "Opens at a higher level";
}

function IndiaTime(Iso: string | null, WithTime = true) {
  if (!Iso) return "";
  return new Date(Iso).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", day: "numeric", month: "short", year: "numeric", ...(WithTime ? { hour: "numeric", minute: "2-digit" } : {}) });
}

// ---------- small pieces -------------------------------------------------------------

function Coin({ size = 16 }: { size?: number }) {
  return <span className="ad-rw-coin" style={{ width: size, height: size, fontSize: Math.max(7, Math.round(size * 0.5)) }} aria-hidden="true"><span>M</span></span>;
}

function Thumb({ url, name, size = 48 }: { url: string | null; name: string; size?: number }) {
  const Src = rewardPhotoSrc(url);
  const [Broken, SetBroken] = useState(false);
  return (
    <span className="ad-rw-thumb" style={{ width: size, height: size }}>
      {Src && !Broken ? <img src={Src} alt="" width={size} height={size} loading="lazy" onError={() => SetBroken(true)} /> : <Gift size={Math.round(size * 0.45)} aria-hidden="true" />}
      <span className="sr-only">{name}</span>
    </span>
  );
}

function Person({ person }: { person: RewardPerson | null }) {
  if (!person) return <span className="text-slate-500">—</span>;
  return (
    <span className="flex min-w-0 items-center gap-3">
      <ProfileAvatar name={person.name} imageUrl={person.photoUrl} role="STUDENT" className="h-10 w-10 text-xs" />
      <span className="min-w-0">
        <span className="ad-rw-name block truncate">{person.name}</span>
        <span className="ad-rw-sub">{person.studentCode}{person.levelCode ? ` · ${person.levelCode}` : ""}{person.isDemo ? " · Demo" : ""}{!person.isActive ? " · Inactive" : ""}</span>
      </span>
    </span>
  );
}

const STATUS_TEXT: Record<RewardStatus, string> = { UNLOCKED: "To Prepare", READY: "Ready", COLLECTED: "Collected", CANCELLED: "Cancelled", REJECTED: "Rejected" };

function StatusChip({ status }: { status: RewardStatus }) {
  return <span className={`ad-rw-chip is-${status.toLowerCase()}`}>{STATUS_TEXT[status]}</span>;
}

function Metric({ label, value, icon, onClick }: { label: string; value: number | string; icon: ReactNode; onClick?: () => void }) {
  const Body = (
    <>
      <div className="math-teacher-icon-chip relative z-10">{icon}</div>
      <p className="relative z-10">{label}</p>
      <p className="relative z-10">{value}</p>
    </>
  );
  return onClick ? (
    <button type="button" onClick={onClick} className="math-teacher-light-metric-card ad-bday-tile relative overflow-hidden rounded-[22px] border p-4 text-left">{Body}</button>
  ) : (
    <div className="math-teacher-light-metric-card relative overflow-hidden rounded-[22px] border p-4">{Body}</div>
  );
}

function Empty({ icon, title, text }: { icon: ReactNode; title: string; text: string }) {
  return (
    <div className="ad-rw-empty">
      <span className="ad-rw-empty-icon">{icon}</span>
      <p className="ad-rw-empty-title">{title}</p>
      <p>{text}</p>
    </div>
  );
}

function SectionHead({ title, description, action }: { title: string; description: ReactNode; action?: ReactNode }) {
  return (
    <div className="mp-headbar ad-rw-head">
      <h2 className="mp-headbar-head ad-rw-h2">{title}</h2>
      <p className="mp-headbar-desc ad-rw-desc">{description}</p>
      {action ? <div className="mp-headbar-act flex flex-wrap gap-2">{action}</div> : null}
    </div>
  );
}

function useInvalidate() {
  const Client = useQueryClient();
  return () => Client.invalidateQueries({ queryKey: KEY });
}

// ---------- reject with a reason -----------------------------------------------------------

const QUICK_REASONS = ["Out of stock at the shop this week", "This reward is no longer available", "Unlocked by mistake, coins returned"];

function RejectDialog({ order, onClose }: { order: AdminRewardOrder | RewardOrder | null; onClose: () => void }) {
  const Invalidate = useInvalidate();
  const [Reason, SetReason] = useState("");
  const [Error, SetError] = useState<string | null>(null);
  const Reject = useMutation({
    mutationFn: () => rejectReward(order!.id, Reason),
    onSuccess: () => { Invalidate(); onClose(); },
    onError: (Problem) => SetError(apiErrorMessage(Problem)),
  });
  useEffect(() => { SetReason(""); SetError(null); }, [order?.id]);
  if (!order) return null;
  return (
    <PaymentsDialog
      open
      title="Reject This Reward"
      kicker={order.itemName}
      onClose={onClose}
      footer={
        <div className="flex flex-wrap justify-end gap-2">
          <button type="button" className="math-button-secondary" onClick={onClose}>Keep It</button>
          <button type="button" className="math-button-primary ad-rw-danger" onClick={() => Reject.mutate()} disabled={Reject.isPending || !Reason.trim()}>
            {Reject.isPending ? <Loader2 size={16} className="animate-spin" /> : null} Reject And Return {Coins_(order.price)} Coins
          </button>
        </div>
      }
    >
      <div className="grid gap-4">
        <p className="ad-rw-desc">The student gets every coin back straight away and sees your reason in My Rewards. Use this when the reward can&apos;t be given.</p>
        <div className="flex flex-wrap gap-2" role="group" aria-label="Quick reasons">
          {QUICK_REASONS.map((Text) => (
            <button key={Text} type="button" className={`ad-rw-quick ${Reason === Text ? "is-on" : ""}`} onClick={() => SetReason(Text)}>{Text}</button>
          ))}
        </div>
        <label className="grid gap-2">
          <span className="ad-rw-label">Reason the student will see</span>
          <textarea className="math-input min-h-[96px]" maxLength={300} value={Reason} onChange={(Event) => SetReason(Event.target.value)} placeholder="For example: out of stock at the shop this week" />
          <span className="ad-rw-hint">{Reason.length} / 300</span>
        </label>
        {Error ? <ErrorState message={Error} /> : null}
      </div>
    </PaymentsDialog>
  );
}

// ---------- To Prepare ------------------------------------------------------------------------

function ShoppingList() {
  const Query = useQuery({ queryKey: [...KEY, "shopping"], queryFn: getShoppingList });
  const Rows = Query.data ?? [];
  const Total = Rows.reduce((Sum, Row) => Sum + Row.count, 0);
  return (
    <div className="ad-rw-panel">
      <SectionHead
        title="Shopping List"
        description={Total ? `${Plural(Total, "reward")} to get ready, by item, so you know what to buy. Demo accounts are left out.` : "Everything unlocked and not yet ready, by item. Demo accounts are left out."}
      />
      {Query.isLoading ? <LoadingState label="Loading" /> : Query.error ? <ErrorState message={apiErrorMessage(Query.error)} /> : Rows.length ? (
        <ul className="ad-rw-shop">
          {Rows.map((Row) => (
            <li key={`${Row.itemId}-${Row.itemName}`}>
              <Thumb url={Row.imageUrl} name={Row.itemName} size={52} />
              <span className="min-w-0">
                <span className="ad-rw-name block">{Row.itemName}</span>
                <span className="ad-rw-sub">Waiting since {IndiaTime(Row.oldest, false)}</span>
              </span>
              <span className="ad-rw-count">×{Row.count}</span>
            </li>
          ))}
        </ul>
      ) : (
        <Empty icon={<ShoppingBag size={20} />} title="Nothing To Buy Right Now" text="When a student unlocks a reward, it appears here until you mark it ready." />
      )}
    </div>
  );
}

function PrepareTab() {
  const Invalidate = useInvalidate();
  const Orders = useQuery({ queryKey: [...KEY, "orders", "UNLOCKED"], queryFn: () => getAdminRewardOrders({ status: "UNLOCKED" }) });
  const [Picked, SetPicked] = useState<Set<string>>(new Set());
  const [Rejecting, SetRejecting] = useState<AdminRewardOrder | null>(null);
  const [Notice, SetNotice] = useState<string | null>(null);
  const List = useMemo(() => [...(Orders.data ?? [])].sort((A, B) => (A.unlockedAt || "").localeCompare(B.unlockedAt || "")), [Orders.data]);
  const Ready = useMutation({
    mutationFn: (Ids: string[]) => markRewardsReady(Ids),
    onSuccess: (Moved) => {
      SetPicked(new Set());
      SetNotice(Moved.length ? `${Plural(Moved.length, "reward")} marked ready. The students can collect them at the centre.` : "Those rewards were already handled.");
      Invalidate();
    },
    onError: (Problem) => SetNotice(apiErrorMessage(Problem)),
  });
  const AllPicked = List.length > 0 && List.every((Order) => Picked.has(Order.id));
  const Toggle = (Id: string) => SetPicked((Current) => { const Next = new Set(Current); if (Next.has(Id)) Next.delete(Id); else Next.add(Id); return Next; });

  return (
    <div className="grid gap-6">
      <ShoppingList />
      <div className="ad-rw-panel">
        <SectionHead
          title="Unlocked, Waiting For You"
          description="Oldest first. Mark a reward ready once it's at the centre, and the student is told they can collect it. A student can still cancel until you do."
          action={
            <button type="button" className="math-button-primary inline-flex items-center gap-2" onClick={() => Ready.mutate([...Picked])} disabled={!Picked.size || Ready.isPending}>
              {Ready.isPending ? <Loader2 size={16} className="animate-spin" /> : <PackageCheck size={16} />}
              {Picked.size ? `Mark ${Picked.size} Ready` : "Mark Ready"}
            </button>
          }
        />
        {Notice ? <p className="ad-rw-notice" role="status">{Notice}</p> : null}
        {Orders.isLoading ? <LoadingState label="Loading" /> : Orders.error ? <ErrorState message={apiErrorMessage(Orders.error)} /> : List.length ? (
          <div className="overflow-x-auto">
            <table className="ad-cards w-full table-fixed text-left text-sm">
              <colgroup>
                <col className="w-[52px]" />
                <col className="w-[16%]" />
                <col className="w-[28%]" />
                <col className="w-[28%]" />
                <col className="w-[10%]" />
                <col className="w-[18%]" />
              </colgroup>
              <thead>
                <tr>
                  <th className="px-3 py-2">
                    <input type="checkbox" className="ad-rw-check" checked={AllPicked} onChange={() => SetPicked(AllPicked ? new Set() : new Set(List.map((Order) => Order.id)))} aria-label="Select every reward" />
                  </th>
                  <th className="px-3 py-2">Unlocked</th>
                  <th className="px-3 py-2">Student</th>
                  <th className="px-3 py-2">Reward</th>
                  <th className="px-3 py-2">Code</th>
                  <th className="px-3 py-2"><span className="sr-only">Actions</span></th>
                </tr>
              </thead>
              <tbody>
                {List.map((Order) => (
                  <tr key={Order.id} className={`border-t border-slate-100 align-middle dark:border-slate-800 ${Picked.has(Order.id) ? "ad-rw-row-on" : ""}`}>
                    <td data-label="Select" className="px-3 py-3"><input type="checkbox" className="ad-rw-check" checked={Picked.has(Order.id)} onChange={() => Toggle(Order.id)} aria-label={`Select ${Order.itemName} for ${Order.student?.name ?? "student"}`} /></td>
                    <td data-label="Unlocked" className="px-3 py-3 font-bold tabular-nums">{IndiaTime(Order.unlockedAt)}</td>
                    <td className="ad-card-title px-3 py-3"><Person person={Order.student} /></td>
                    <td data-label="Reward" className="px-3 py-3">
                      <span className="flex min-w-0 items-center gap-3">
                        <Thumb url={Order.imageUrl} name={Order.itemName} size={44} />
                        <span className="min-w-0"><span className="ad-rw-name block">{Order.itemName}</span><span className="ad-rw-sub inline-flex items-center gap-1"><Coin size={13} /> {Coins_(Order.price)}</span></span>
                      </span>
                    </td>
                    <td data-label="Code" className="px-3 py-3"><span className="ad-rw-code">{Order.pickupCode}</span></td>
                    <td className="ad-card-wide px-3 py-3">
                      <span className="flex flex-wrap justify-end gap-2">
                        <button type="button" className="math-role-action-button h-9 px-3" onClick={() => Ready.mutate([Order.id])} disabled={Ready.isPending}><PackageCheck size={15} /> Ready</button>
                        <button type="button" className="math-role-action-button h-9 px-3" onClick={() => SetRejecting(Order)}><X size={15} /> Reject</button>
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <Empty icon={<ClipboardList size={20} />} title="Nothing Waiting" text="Every unlocked reward has been made ready. New unlocks will appear here." />
        )}
      </div>
      <RejectDialog order={Rejecting} onClose={() => SetRejecting(null)} />
    </div>
  );
}

// ---------- Hand Over -----------------------------------------------------------------------

function CodeLooking(Value: string) {
  return /^[A-Za-z0-9]{3}-?[A-Za-z0-9]{3}$/.test(Value.trim().replace(/\s+/g, ""));
}

function HandOverTab() {
  const Invalidate = useInvalidate();
  const [Text, SetText] = useState("");
  const [Search_, SetSearch] = useState("");
  const [Found, SetFound] = useState<Awaited<ReturnType<typeof findRewardCode>> | null>(null);
  const [FindError, SetFindError] = useState<string | null>(null);
  const [Done, SetDone] = useState<string | null>(null);
  const [Rejecting, SetRejecting] = useState<RewardOrder | null>(null);
  const InputRef = useRef<HTMLInputElement>(null);
  const Ready = useQuery({ queryKey: [...KEY, "orders", "READY", Search_], queryFn: () => getAdminRewardOrders({ status: "READY", q: Search_ || undefined }) });

  const Find = useMutation({
    mutationFn: (Code: string) => findRewardCode(Code),
    onSuccess: (Data) => { SetFound(Data); SetFindError(null); },
    onError: (Problem) => { SetFound(null); SetFindError(apiErrorMessage(Problem)); },
  });
  const Collect = useMutation({
    mutationFn: (Order: { id: string; itemName: string; studentName: string }) => markRewardCollected(Order.id).then(() => Order),
    onSuccess: (Order) => {
      SetDone(`${Order.itemName} handed over to ${Order.studentName}, ${IndiaTime(new Date().toISOString())}.`);
      if (Found) Find.mutate(Found.match.pickupCode);
      Invalidate();
    },
    onError: (Problem) => SetDone(apiErrorMessage(Problem)),
  });

  const Submit = () => {
    const Clean = Text.trim();
    SetDone(null);
    if (!Clean) return;
    if (CodeLooking(Clean)) {
      SetSearch("");
      Find.mutate(Clean);
    } else {
      SetFound(null);
      SetFindError(null);
      SetSearch(Clean);
    }
  };

  return (
    <div className="grid gap-6">
      <div className="ad-rw-panel ad-rw-desk">
        <SectionHead title="Hand Over At The Centre" description="Type the student's pickup code (any case, with or without the dash) or their name. The system records who handed the reward over and when." />
        <form className="ad-rw-desk-form" onSubmit={(Event) => { Event.preventDefault(); Submit(); }}>
          <div className="relative min-w-0 flex-1">
            <Ticket className="absolute left-4 top-1/2 -translate-y-1/2 text-slate-400" size={20} />
            <input
              ref={InputRef}
              className="math-input ad-rw-desk-input"
              value={Text}
              onChange={(Event) => SetText(Event.target.value)}
              placeholder="K7Q-3MX or a student's name"
              aria-label="Pickup code or student name"
              autoComplete="off"
              spellCheck={false}
            />
          </div>
          <button type="submit" className="math-button-primary inline-flex items-center gap-2" disabled={!Text.trim() || Find.isPending}>
            {Find.isPending ? <Loader2 size={16} className="animate-spin" /> : <Search size={16} />} Find
          </button>
        </form>
        {Done ? <p className="ad-rw-notice is-good" role="status"><Check size={16} /> {Done}</p> : null}
        {FindError ? <ErrorState message={FindError} /> : null}
        {Found ? (
          <div className="ad-rw-found">
            <Person person={Found.student} />
            {Found.open.length ? (
              <ul className="ad-rw-found-list">
                {Found.open.map((Order) => (
                  <li key={Order.id} className={Order.id === Found.match.id ? "is-match" : ""}>
                    <Thumb url={Order.imageUrl} name={Order.itemName} size={56} />
                    <span className="min-w-0">
                      <span className="ad-rw-name block">{Order.itemName}</span>
                      <span className="ad-rw-sub"><span className="ad-rw-code is-small">{Order.pickupCode}</span> · Unlocked {IndiaTime(Order.unlockedAt, false)}</span>
                    </span>
                    <StatusChip status={Order.status} />
                    <span className="flex flex-wrap justify-end gap-2">
                      <button type="button" className="math-button-primary inline-flex items-center gap-2" onClick={() => Collect.mutate({ id: Order.id, itemName: Order.itemName, studentName: Found.student?.name ?? "the student" })} disabled={Collect.isPending}>
                        <HandCoins size={16} /> Hand Over
                      </button>
                      <button type="button" className="math-role-action-button h-10 px-3" onClick={() => SetRejecting(Order)}><X size={15} /> Reject</button>
                    </span>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="ad-rw-desc">
                {Found.match.status === "COLLECTED"
                  ? `${Found.match.itemName} was already handed over on ${IndiaTime(Found.match.collectedAt)}.`
                  : `${Found.match.itemName} is ${STATUS_TEXT[Found.match.status].toLowerCase()}, so there's nothing to hand over.`}
              </p>
            )}
          </div>
        ) : null}
      </div>

      <div className="ad-rw-panel">
        <SectionHead title={Search_ ? `Ready For “${Search_}”` : "Ready To Hand Over"} description="Rewards that are at the centre and waiting for their student, oldest first." />
        {Ready.isLoading ? <LoadingState label="Loading" /> : Ready.error ? <ErrorState message={apiErrorMessage(Ready.error)} /> : Ready.data?.length ? (
          <div className="overflow-x-auto">
            <table className="ad-cards w-full table-fixed text-left text-sm">
              <colgroup>
                <col className="w-[28%]" />
                <col className="w-[30%]" />
                <col className="w-[12%]" />
                <col className="w-[14%]" />
                <col className="w-[16%]" />
              </colgroup>
              <thead>
                <tr>
                  <th className="px-3 py-2">Student</th>
                  <th className="px-3 py-2">Reward</th>
                  <th className="px-3 py-2">Code</th>
                  <th className="px-3 py-2">Ready Since</th>
                  <th className="px-3 py-2"><span className="sr-only">Actions</span></th>
                </tr>
              </thead>
              <tbody>
                {[...Ready.data].sort((A, B) => (A.readyAt || "").localeCompare(B.readyAt || "")).map((Order) => (
                  <tr key={Order.id} className="border-t border-slate-100 align-middle dark:border-slate-800">
                    <td className="ad-card-title px-3 py-3"><Person person={Order.student} /></td>
                    <td data-label="Reward" className="px-3 py-3">
                      <span className="flex min-w-0 items-center gap-3"><Thumb url={Order.imageUrl} name={Order.itemName} size={44} /><span className="ad-rw-name min-w-0">{Order.itemName}</span></span>
                    </td>
                    <td data-label="Code" className="px-3 py-3"><span className="ad-rw-code">{Order.pickupCode}</span></td>
                    <td data-label="Ready Since" className="px-3 py-3 font-bold tabular-nums">{IndiaTime(Order.readyAt, false)}</td>
                    <td className="ad-card-wide px-3 py-3">
                      <span className="flex justify-end">
                        <button type="button" className="math-button-primary inline-flex items-center gap-2" onClick={() => Collect.mutate({ id: Order.id, itemName: Order.itemName, studentName: Order.student?.name ?? "the student" })} disabled={Collect.isPending}>
                          <HandCoins size={16} /> Hand Over
                        </button>
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <Empty icon={<PackageCheck size={20} />} title={Search_ ? "No Ready Rewards Match" : "Nothing Ready Yet"} text={Search_ ? "Check the spelling, or try the student's pickup code." : "Rewards you mark ready in To Prepare wait here for their students."} />
        )}
      </div>
      <RejectDialog order={Rejecting} onClose={() => { SetRejecting(null); if (Found) Find.mutate(Found.match.pickupCode); }} />
    </div>
  );
}

// ---------- History -----------------------------------------------------------------------

function WhoLine({ order }: { order: AdminRewardOrder }) {
  if (order.status === "COLLECTED") return <span className="ad-rw-sub">Handed over by {order.collectedBy || "an admin"} · {IndiaTime(order.collectedAt)}</span>;
  if (order.status === "READY") return <span className="ad-rw-sub">Ready since {IndiaTime(order.readyAt)}{order.readyBy ? ` · ${order.readyBy}` : ""}</span>;
  if (order.status === "CANCELLED") return <span className="ad-rw-sub">Cancelled by the student · {IndiaTime(order.closedAt)} · coins returned</span>;
  if (order.status === "REJECTED") return <span className="ad-rw-sub">Rejected by {order.closedBy || "an admin"} · {IndiaTime(order.closedAt)}{order.closeReason ? ` · “${order.closeReason}”` : ""}</span>;
  return <span className="ad-rw-sub">Waiting to be made ready</span>;
}

function HistoryTab() {
  const [Filters, SetFilters] = useState<OrderFilters>({ status: "ALL", q: "", start: "", end: "" });
  const [Exporting, SetExporting] = useState(false);
  const [ExportError, SetExportError] = useState<string | null>(null);
  const Orders = useQuery({ queryKey: [...KEY, "orders", "history", Filters], queryFn: () => getAdminRewardOrders(Filters), placeholderData: (Previous) => Previous });
  const Set_ = (Key: keyof OrderFilters) => (Value: string) => SetFilters((Current) => ({ ...Current, [Key]: Value }));
  const Export = async () => {
    SetExporting(true);
    SetExportError(null);
    try {
      saveBlob(await downloadRewardOrders(Filters), "MathPath Rewards.xlsx");
    } catch (Problem) {
      SetExportError(apiErrorMessage(Problem));
    } finally {
      SetExporting(false);
    }
  };
  return (
    <div className="ad-rw-panel">
      <SectionHead
        title="Every Reward"
        description="Every reward ever unlocked, newest first: who unlocked it, when it was made ready, who handed it over, and anything cancelled or rejected with its reason."
        action={
          <button type="button" className="math-button-secondary inline-flex items-center gap-2" onClick={Export} disabled={Exporting || !Orders.data?.length}>
            {Exporting ? <Loader2 size={16} className="animate-spin" /> : <Download size={16} />} Excel
          </button>
        }
      />
      <div className="grid w-full gap-3 sm:grid-cols-2 xl:grid-cols-[minmax(0,1fr)_190px_170px_170px]">
        <div className="relative sm:col-span-2 xl:col-span-1">
          <Search className="absolute left-4 top-1/2 -translate-y-1/2 text-slate-400" size={18} />
          <input className="math-input pl-11" value={Filters.q} onChange={(Event) => Set_("q")(Event.target.value)} placeholder="Search by student, ID, reward or code" aria-label="Search rewards" />
        </div>
        <select className="math-select" value={Filters.status} onChange={(Event) => Set_("status")(Event.target.value)} aria-label="Filter by status">
          <option value="ALL">All Statuses</option>
          <option value="OPEN">Not Yet Collected</option>
          <option value="UNLOCKED">To Prepare</option>
          <option value="READY">Ready</option>
          <option value="COLLECTED">Collected</option>
          <option value="CANCELLED">Cancelled</option>
          <option value="REJECTED">Rejected</option>
        </select>
        <input type="date" className="math-input" value={Filters.start} onChange={(Event) => Set_("start")(Event.target.value)} aria-label="Unlocked from" />
        <input type="date" className="math-input" value={Filters.end} onChange={(Event) => Set_("end")(Event.target.value)} aria-label="Unlocked up to" />
      </div>
      {ExportError ? <ErrorState message={ExportError} /> : null}
      {Orders.isLoading ? <LoadingState label="Loading" /> : Orders.error ? <ErrorState message={apiErrorMessage(Orders.error)} /> : Orders.data?.length ? (
        <div className="overflow-x-auto">
          <table className="ad-cards w-full table-fixed text-left text-sm">
            <colgroup>
              <col className="w-[15%]" />
              <col className="w-[24%]" />
              <col className="w-[33%]" />
              <col className="w-[10%]" />
              <col className="w-[18%]" />
            </colgroup>
            <thead>
              <tr>
                <th className="px-3 py-2">Unlocked</th>
                <th className="px-3 py-2">Student</th>
                <th className="px-3 py-2">Reward</th>
                <th className="px-3 py-2">Code</th>
                <th className="px-3 py-2">Status</th>
              </tr>
            </thead>
            <tbody>
              {Orders.data.map((Order) => (
                <tr key={Order.id} className="border-t border-slate-100 align-top dark:border-slate-800">
                  <td data-label="Unlocked" className="px-3 py-3 font-bold tabular-nums">{IndiaTime(Order.unlockedAt)}</td>
                  <td className="ad-card-title px-3 py-3"><Person person={Order.student} /></td>
                  <td data-label="Reward" className="ad-card-wide px-3 py-3">
                    <span className="flex min-w-0 items-start gap-3">
                      <Thumb url={Order.imageUrl} name={Order.itemName} size={44} />
                      <span className="grid min-w-0 gap-1">
                        <span className="ad-rw-name">{Order.itemName}</span>
                        <span className="ad-rw-sub inline-flex items-center gap-1"><Coin size={13} /> {Coins_(Order.price)}</span>
                        <WhoLine order={Order} />
                      </span>
                    </span>
                  </td>
                  <td data-label="Code" className="px-3 py-3"><span className="ad-rw-code">{Order.pickupCode}</span></td>
                  <td data-label="Status" className="px-3 py-3"><StatusChip status={Order.status} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <Empty icon={<History size={20} />} title="No Rewards Match" text="Try another search, status or date range." />
      )}
    </div>
  );
}

// ---------- Catalogue -----------------------------------------------------------------------

type Draft = { name: string; description: string; price: string; unlimited: boolean; stock: string; isActive: boolean; tier: number | null };

function PreviewCard({ draft, photo, opens }: { draft: Draft; photo: string | null; opens: string }) {
  const Price = Number(draft.price) || 0;
  const Out = !draft.unlimited && draft.stock !== "" && Number(draft.stock) <= 0;
  return (
    <div className="ad-rw-preview" aria-label="How students will see this reward">
      <p className="ad-rw-label">What Students See</p>
      <div className={`ad-rw-pcard${Out ? " is-out" : ""}`}>
        <span className="ad-rw-pcase">{photo ? <img src={photo} alt="" /> : <span className="ad-rw-pcase-empty"><ImagePlus size={30} /><span>Add a photo</span></span>}</span>
        <span className="ad-rw-pbody">
          <span className="ad-rw-pname">{draft.name.trim() || "Reward name"}</span>
          <span className="ad-rw-pfoot">
            <span className="ad-rw-pprice"><span className="ad-rw-pring"><Coin size={24} /></span>{Price ? Coins_(Price) : "—"}</span>
            {Out ? <span className="ad-rw-pout">Not available right now</span> : <span className="ad-rw-pgo">Unlock</span>}
          </span>
        </span>
      </div>
      <p className="ad-rw-hint">A student with enough coins sees Unlock. Everyone else sees how many more coins they need.</p>
      <p className="ad-rw-hint"><strong>{opens}.</strong>{opens.startsWith("Opens at") ? " Students who haven't reached it yet see it locked, with where it opens." : ""}</p>
    </div>
  );
}

function ItemEditor({ item, onClose }: { item: AdminRewardItem | "new" | null; onClose: () => void }) {
  const Invalidate = useInvalidate();
  const Existing = item && item !== "new" ? item : null;
  const [Draft_, SetDraft] = useState<Draft>({ name: "", description: "", price: "", unlimited: true, stock: "", isActive: true, tier: null });
  const Rules = useQuery({ queryKey: [...KEY, "coin-rules"], queryFn: getCoinRules, staleTime: 60_000 });
  const [File_, SetFile] = useState<File | null>(null);
  const [Local, SetLocal] = useState<string | null>(null);
  const [Error, SetError] = useState<string | null>(null);
  const [Saving, SetSaving] = useState(false);
  const FileRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    SetError(null);
    SetFile(null);
    SetLocal(null);
    SetDraft(Existing
      ? { name: Existing.name, description: Existing.description ?? "", price: String(Existing.price), unlimited: Existing.stock === null, stock: Existing.stock === null ? "" : String(Existing.stock), isActive: Existing.isActive, tier: Existing.tier }
      : { name: "", description: "", price: "", unlimited: true, stock: "", isActive: true, tier: null });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [item]);
  useEffect(() => () => { if (Local) URL.revokeObjectURL(Local); }, [Local]);

  if (!item) return null;
  const Photo = Local || (Existing?.imageUrl ? rewardPhotoSrc(Existing.imageUrl) : null);
  const Field = (Key: keyof Draft) => (Value: string | boolean) => SetDraft((Current) => ({ ...Current, [Key]: Value }));
  // a new reward follows its price until a tier is picked
  const Tier = Draft_.tier ?? TierForPrice(Number(Draft_.price) || 0);
  const PickFile = (Picked: File | null) => {
    SetError(null);
    if (!Picked) return;
    if (!/^image\/(jpeg|png|webp)$/.test(Picked.type)) { SetError("Use a JPG, PNG or WebP photo."); return; }
    if (Picked.size > 5 * 1024 * 1024) { SetError("The photo is bigger than 5 MB. Choose a smaller one."); return; }
    SetFile(Picked);
    SetLocal(URL.createObjectURL(Picked));
  };
  const Save = async () => {
    SetError(null);
    const Price = Number(Draft_.price);
    if (!Draft_.name.trim()) return SetError("Give the reward a name.");
    if (!Number.isInteger(Price) || Price < 1) return SetError("The price must be a whole number of coins, 1 or more.");
    if (!Draft_.unlimited && (Draft_.stock === "" || !Number.isInteger(Number(Draft_.stock)) || Number(Draft_.stock) < 0)) return SetError("Stock must be a whole number, 0 or more, or choose Unlimited.");
    const Payload = { name: Draft_.name, description: Draft_.description.trim() || null, price: Price, stock: Draft_.unlimited ? null : Number(Draft_.stock), isActive: Draft_.isActive, tier: Tier };
    SetSaving(true);
    try {
      const Saved = Existing ? await updateRewardItem(Existing.id, Payload) : await createRewardItem(Payload);
      if (File_) await uploadRewardPhoto(Saved.item.id, File_);
      Invalidate();
      onClose();
    } catch (Problem) {
      SetError(apiErrorMessage(Problem));
    } finally {
      SetSaving(false);
    }
  };

  return (
    <PaymentsDialog
      open
      wide
      title={Existing ? "Edit Reward" : "Add A Reward"}
      kicker={Existing ? Existing.name : "Rewards"}
      onClose={onClose}
      footer={
        <div className="flex flex-wrap justify-end gap-2">
          <button type="button" className="math-button-secondary" onClick={onClose} disabled={Saving}>Cancel</button>
          <button type="button" className="math-button-primary inline-flex items-center gap-2" onClick={Save} disabled={Saving}>
            {Saving ? <Loader2 size={16} className="animate-spin" /> : <Check size={16} />} {Existing ? "Save Changes" : "Add Reward"}
          </button>
        </div>
      }
    >
      <div className="ad-rw-editor">
        <div className="grid gap-4">
          <div className="grid gap-2">
            <span className="ad-rw-label">Photo</span>
            <button
              type="button"
              className="ad-rw-drop"
              onClick={() => FileRef.current?.click()}
              onDragOver={(Event) => Event.preventDefault()}
              onDrop={(Event) => { Event.preventDefault(); PickFile(Event.dataTransfer.files?.[0] ?? null); }}
            >
              <ImagePlus size={20} />
              <span>{Photo ? "Change Photo" : "Choose A Photo"}</span>
              <span className="ad-rw-hint">JPG, PNG or WebP, up to 5 MB. It is squared and placed on white for the store.</span>
            </button>
            <input ref={FileRef} type="file" accept="image/jpeg,image/png,image/webp" className="sr-only" onChange={(Event) => { PickFile(Event.target.files?.[0] ?? null); Event.target.value = ""; }} aria-label="Reward photo" />
          </div>
          <label className="grid gap-2">
            <span className="ad-rw-label">Name</span>
            <input className="math-input" maxLength={120} value={Draft_.name} onChange={(Event) => Field("name")(Event.target.value)} placeholder="For example: Parker Vector Ball Pen" />
          </label>
          <label className="grid gap-2">
            <span className="ad-rw-label">Description</span>
            <textarea className="math-input min-h-[88px]" maxLength={400} value={Draft_.description} onChange={(Event) => Field("description")(Event.target.value)} placeholder="One or two lines a student will read before unlocking it" />
            <span className="ad-rw-hint">{Draft_.description.length} / 400</span>
          </label>
          <div className="grid gap-4 sm:grid-cols-2">
            <label className="grid gap-2">
              <span className="ad-rw-label">Price In MathCoins</span>
              <input className="math-input" inputMode="numeric" value={Draft_.price} onChange={(Event) => Field("price")(Event.target.value.replace(/[^\d]/g, ""))} placeholder="e.g. 2400" />
            </label>
            <div className="grid gap-2">
              <span className="ad-rw-label">Stock</span>
              <div className="flex flex-wrap items-center gap-2">
                <button type="button" className={`ad-rw-quick ${Draft_.unlimited ? "is-on" : ""}`} aria-pressed={Draft_.unlimited} onClick={() => Field("unlimited")(true)}>Unlimited</button>
                <button type="button" className={`ad-rw-quick ${!Draft_.unlimited ? "is-on" : ""}`} aria-pressed={!Draft_.unlimited} onClick={() => Field("unlimited")(false)}>Limited</button>
                {!Draft_.unlimited ? <input className="math-input w-28" inputMode="numeric" value={Draft_.stock} onChange={(Event) => Field("stock")(Event.target.value.replace(/[^\d]/g, ""))} aria-label="How many are left" placeholder="Left" /> : null}
              </div>
            </div>
          </div>
          <div className="grid gap-2">
            <span className="ad-rw-label">Tier</span>
            <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Tier">
              {[1, 2, 3, 4].map((Each) => (
                <button key={Each} type="button" className={`ad-rw-quick ${Tier === Each ? "is-on" : ""}`} aria-pressed={Tier === Each} onClick={() => SetDraft((Current) => ({ ...Current, tier: Each }))}>
                  Tier {Each}
                </button>
              ))}
            </div>
            <span className="ad-rw-hint">
              {TierOpens(Tier, Rules.data?.rules)}.
              {Draft_.tier === null ? " Set from the price; pick another tier to change it." : ""} The level each tier opens at is in Coin Rules.
            </span>
          </div>
          <label className="ad-rw-toggle">
            <input type="checkbox" checked={Draft_.isActive} onChange={(Event) => Field("isActive")(Event.target.checked)} />
            <span>
              <span className="ad-rw-name block">In The Store</span>
              <span className="ad-rw-sub">Switch off to hide it from students. Rewards already unlocked are not affected.</span>
            </span>
          </label>
          {Existing ? <p className="ad-rw-hint">Changing the price or name never changes a reward a student has already unlocked.</p> : null}
          {Error ? <ErrorState message={Error} /> : null}
        </div>
        <PreviewCard draft={Draft_} photo={Photo} opens={TierOpens(Tier, Rules.data?.rules)} />
      </div>
    </PaymentsDialog>
  );
}

function CatalogueTab() {
  const Invalidate = useInvalidate();
  const Items = useQuery({ queryKey: [...KEY, "items"], queryFn: getAdminRewardItems });
  const Rules = useQuery({ queryKey: [...KEY, "coin-rules"], queryFn: getCoinRules, staleTime: 60_000 });
  const [Editing, SetEditing] = useState<AdminRewardItem | "new" | null>(null);
  const [Error, SetError] = useState<string | null>(null);
  const Toggle = useMutation({
    mutationFn: (Item: AdminRewardItem) => updateRewardItem(Item.id, { isActive: !Item.isActive }),
    onSuccess: Invalidate,
    onError: (Problem) => SetError(apiErrorMessage(Problem)),
  });
  const Move = useMutation({
    mutationFn: (Ids: string[]) => reorderRewardItems(Ids),
    onSuccess: Invalidate,
    onError: (Problem) => SetError(apiErrorMessage(Problem)),
  });
  const List = Items.data ?? [];
  const Shift = (Index: number, By: number) => {
    const Ids = List.map((Item) => Item.id);
    const Target = Index + By;
    if (Target < 0 || Target >= Ids.length) return;
    [Ids[Index], Ids[Target]] = [Ids[Target], Ids[Index]];
    Move.mutate(Ids);
  };
  const Off = List.filter((Item) => !Item.isActive).length;
  const Empty_ = List.filter((Item) => Item.isActive && !Item.inStock).length;

  return (
    <div className="ad-rw-panel">
      <SectionHead
        title="The Catalogue"
        description={`${Plural(List.length, "reward")}${Off ? `, ${Off} switched off` : ""}${Empty_ ? `, ${Empty_} out of stock` : ""}. Students see them in this order. Out of stock rewards stay on the shelf, greyed out, so students can still aim for them. Each reward's tier decides the level it opens at (Coin Rules).`}
        action={
          <button type="button" className="math-button-primary inline-flex items-center gap-2" onClick={() => SetEditing("new")}>
            <Plus size={16} /> Add A Reward
          </button>
        }
      />
      {Error ? <ErrorState message={Error} /> : null}
      {Items.isLoading ? <LoadingState label="Loading" /> : Items.error ? <ErrorState message={apiErrorMessage(Items.error)} /> : List.length ? (
        <ul className="ad-rw-items">
          {List.map((Item, Index) => (
            <li key={Item.id} className={`ad-rw-item${Item.isActive ? "" : " is-off"}${Item.isActive && !Item.inStock ? " is-out" : ""}`}>
              <span className="ad-rw-item-case">
                <Thumb url={Item.imageUrl} name={Item.name} size={140} />
                <span className="ad-rw-item-order">{Index + 1}</span>
                <span className="ad-rw-item-move">
                  <button type="button" onClick={() => Shift(Index, -1)} disabled={Index === 0 || Move.isPending} aria-label={`Move ${Item.name} up`} title="Show earlier in the store"><ArrowUp size={15} /></button>
                  <button type="button" onClick={() => Shift(Index, 1)} disabled={Index === List.length - 1 || Move.isPending} aria-label={`Move ${Item.name} down`} title="Show later in the store"><ArrowDown size={15} /></button>
                </span>
              </span>
              <span className="ad-rw-item-body">
                <span className="ad-rw-name block">{Item.name}</span>
                <span className="ad-rw-item-price"><Coin size={18} /> {Coins_(Item.price)}</span>
                <span className="ad-rw-item-tags">
                  <span className={`ad-cr-tier-tag is-t${Item.tier}`} title={TierOpens(Item.tier, Rules.data?.rules)}>Tier {Item.tier}</span>
                  <span className={`ad-rw-chip ${Item.isActive ? "is-ready" : "is-cancelled"}`}>{Item.isActive ? "In The Store" : "Switched Off"}</span>
                  <span className={`ad-rw-chip ${Item.stock === null ? "is-plain" : Item.inStock ? "is-plain" : "is-rejected"}`}>{Item.stock === null ? "Unlimited" : Item.inStock ? `${Item.stock} left` : "Out Of Stock"}</span>
                </span>
                <span className="ad-rw-sub">{Item.unlocked ? `Unlocked ${Item.unlocked} · collected ${Item.collected}${Item.waiting ? ` · ${Item.waiting} to prepare` : ""}` : "Not unlocked yet"}</span>
              </span>
              <span className="ad-rw-item-actions">
                <button type="button" className="math-role-action-button h-9 px-3" onClick={() => SetEditing(Item)}><Pencil size={15} /> Edit</button>
                <button type="button" className="math-role-action-button h-9 px-3" onClick={() => Toggle.mutate(Item)} disabled={Toggle.isPending}><Power size={15} /> {Item.isActive ? "Switch Off" : "Switch On"}</button>
              </span>
            </li>
          ))}
        </ul>
      ) : (
        <Empty icon={<Gift size={20} />} title="No Rewards Yet" text="Add the first reward students can unlock with their MathCoins." />
      )}
      <ItemEditor item={Editing} onClose={() => SetEditing(null)} />
    </div>
  );
}

// ---------- Student Coins ----------------------------------------------------------------------

function CoinHistoryDialog({ student, onClose }: { student: CoinStudent | null; onClose: () => void }) {
  const [Extra, SetExtra] = useState<CoinEntry[]>([]);
  const [Next, SetNext] = useState<string | null>(null);
  const First = useQuery({ queryKey: [...KEY, "coin-history", student?.studentId], queryFn: () => getStudentCoinHistory(student!.studentId), enabled: Boolean(student) });
  const More = useMutation({ mutationFn: (Before: string) => getStudentCoinHistory(student!.studentId, Before) });
  useEffect(() => { SetExtra([]); SetNext(First.data?.next ?? null); }, [First.data, student?.studentId]);
  if (!student) return null;
  const Entries = [...(First.data?.entries ?? []), ...Extra];
  return (
    <PaymentsDialog open wide title="Coin History" kicker={`${student.name} · ${student.studentCode}`} onClose={onClose}>
      <div className="grid gap-4">
        <div className="ad-rw-wallet">
          <span><span className="ad-rw-label">Balance</span><strong><Coin size={18} /> {Coins_(student.balance)}</strong></span>
          <span><span className="ad-rw-label">Earned</span><strong>{Coins_(student.earned)}</strong></span>
          <span><span className="ad-rw-label">Spent</span><strong>{Coins_(student.spent)}</strong></span>
        </div>
        {First.isLoading ? <LoadingState label="Loading" /> : First.error ? <ErrorState message={apiErrorMessage(First.error)} /> : Entries.length ? (
          <ul className="ad-rw-ledger">
            {Entries.map((Entry) => (
              <li key={Entry.id} className={Entry.coins < 0 ? "is-out" : Entry.type === "REFUND" ? "is-back" : "is-in"}>
                <span className="ad-rw-sub tabular-nums">{IndiaTime(Entry.at)}</span>
                <span className="ad-rw-ledger-label">{Entry.label}</span>
                <span className="ad-rw-ledger-coins">{Entry.coins > 0 ? "+" : "−"}{Coins_(Math.abs(Entry.coins))}</span>
              </li>
            ))}
          </ul>
        ) : <Empty icon={<Coins size={20} />} title="No Coins Yet" text="Coins appear here as the student finishes DPS sheets, mocks and assessments, and reaches milestones." />}
        {Next ? (
          <button type="button" className="math-button-secondary justify-self-center" disabled={More.isPending} onClick={() => More.mutate(Next, { onSuccess: (Data) => { SetExtra((Current) => [...Current, ...Data.entries]); SetNext(Data.next); } })}>
            {More.isPending ? "Loading…" : "Show Earlier"}
          </button>
        ) : null}
      </div>
    </PaymentsDialog>
  );
}

function CoinsTab() {
  const [Query_, SetQuery] = useState("");
  const [LevelId, SetLevelId] = useState("ALL");
  const [Open, SetOpen] = useState<CoinStudent | null>(null);
  const Data = useQuery({ queryKey: [...KEY, "coins", Query_, LevelId], queryFn: () => getCoinStudents(Query_ || undefined, LevelId), placeholderData: (Previous) => Previous });
  const Students = Data.data?.students ?? [];
  const Total = Students.reduce((Sum, Student) => Sum + Student.balance, 0);
  return (
    <div className="ad-rw-panel">
      <SectionHead title="Student Coins" description={Data.data ? `${Plural(Students.length, "active student")} holding ${Coins_(Total)} MathCoins between them, highest balance first. Coin History shows every coin earned and spent.` : "Every active student's MathCoins, highest balance first."} />
      <div className="grid w-full gap-3 sm:grid-cols-[minmax(0,1fr)_200px]">
        <div className="relative">
          <Search className="absolute left-4 top-1/2 -translate-y-1/2 text-slate-400" size={18} />
          <input className="math-input pl-11" value={Query_} onChange={(Event) => SetQuery(Event.target.value)} placeholder="Search by name or student ID" aria-label="Search students" />
        </div>
        <select className="math-select" value={LevelId} onChange={(Event) => SetLevelId(Event.target.value)} aria-label="Filter by level">
          <option value="ALL">All Levels</option>
          {Data.data?.levels.map((Level) => <option key={Level.id} value={Level.id}>{Level.code}</option>)}
        </select>
      </div>
      {Data.isLoading ? <LoadingState label="Loading" /> : Data.error ? <ErrorState message={apiErrorMessage(Data.error)} /> : Students.length ? (
        <div className="overflow-x-auto">
          <table className="ad-cards w-full table-fixed text-left text-sm">
            <colgroup>
              <col className="w-[32%]" />
              <col className="w-[13%]" />
              <col className="w-[13%]" />
              <col className="w-[13%]" />
              <col className="w-[11%]" />
              <col className="w-[18%]" />
            </colgroup>
            <thead>
              <tr>
                <th className="px-3 py-2">Student</th>
                <th className="px-3 py-2 text-right">Balance</th>
                <th className="px-3 py-2 text-right">Earned</th>
                <th className="px-3 py-2 text-right">Spent</th>
                <th className="px-3 py-2 text-right">Open</th>
                <th className="px-3 py-2"><span className="sr-only">Actions</span></th>
              </tr>
            </thead>
            <tbody>
              {Students.map((Student) => (
                <tr key={Student.studentId} className="border-t border-slate-100 align-middle dark:border-slate-800">
                  <td className="ad-card-title px-3 py-3"><Person person={Student} /></td>
                  <td data-label="Balance" className="px-3 py-3 text-right"><span className="ad-rw-balance"><Coin size={15} /> {Coins_(Student.balance)}</span></td>
                  <td data-label="Earned" className="px-3 py-3 text-right font-bold tabular-nums">{Coins_(Student.earned)}</td>
                  <td data-label="Spent" className="px-3 py-3 text-right font-bold tabular-nums">{Coins_(Student.spent)}</td>
                  <td data-label="Open Rewards" className="px-3 py-3 text-right font-bold tabular-nums">{Student.openRewards || "—"}</td>
                  <td className="ad-card-wide px-3 py-3">
                    <span className="flex justify-end">
                      <button type="button" className="math-role-action-button h-9 px-3" onClick={() => SetOpen(Student)}><History size={15} /> Coin History</button>
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <Empty icon={<Coins size={20} />} title="No Students Match" text="Try another name, student ID or level." />
      )}
      <CoinHistoryDialog student={Open} onClose={() => SetOpen(null)} />
    </div>
  );
}

// ---------- Coin Rules (2026-12-09) -----------------------------------------------------------
/* Five sub-tabs, each one simple screen: Overview (the budget), Practice
   Sheets, Mocks & Assessments, Milestones and Reward Tiers. Every rule is one
   row: its name and what it does on the left, a short sentence with the
   number(s) on the right. All sub-tabs edit one draft; a save bar appears only
   when something has changed. */

type NumberKey = Exclude<keyof CoinRules, "tier2From" | "tier3From" | "tier4From">;
type RulesDraft = Record<NumberKey, string> & { tier2From: string[]; tier3From: string[]; tier4From: string[] };
type RulesView = "overview" | "sheets" | "mocks" | "milestones" | "tiers";
const RULES_VIEWS: [RulesView, string][] = [
  ["overview", "Overview"],
  ["sheets", "Practice Sheets"],
  ["mocks", "Mocks & Assessments"],
  ["milestones", "Milestones"],
  ["tiers", "Reward Tiers"],
];
const TIER_KEYS = { 2: "tier2From", 3: "tier3From", 4: "tier4From" } as const;

function ToDraft(Rules: CoinRules): RulesDraft {
  const Out = {} as RulesDraft;
  for (const [Key, Value] of Object.entries(Rules)) {
    (Out as Record<string, string | string[]>)[Key] = Array.isArray(Value) ? [...Value] : String(Value);
  }
  return Out;
}

function FromDraft(Draft: RulesDraft): Partial<CoinRules> {
  const Out: Record<string, number | string[]> = {};
  for (const [Key, Value] of Object.entries(Draft)) Out[Key] = Array.isArray(Value) ? Value : Number(Value);
  return Out as Partial<CoinRules>;
}

/** What one sheet pays under the rules being edited (coin_rules.SheetCoins). */
function SheetPays(D: RulesDraft, Accuracy: number, OnTime: boolean, Fast: boolean) {
  const N = (Key: NumberKey) => Number(D[Key]) || 0;
  if (Accuracy < N("sheetMinPercent")) return 0;
  const Times = Accuracy >= N("sheetTopPercent") ? N("sheetTopTimes") : Accuracy >= N("sheetGoodPercent") ? N("sheetGoodTimes") : 1;
  const Speed = Fast && Accuracy >= N("sheetSpeedMinPercent") ? N("sheetSpeedCoins") : 0;
  return Math.round(N("sheetBase") * Times) + (OnTime ? N("sheetOnTime") : 0) + Speed;
}

/** The tier open at each level of a path (coin_rules.TierFor, along one path). */
function PathTiers(Path: string[], D: RulesDraft) {
  return Path.map((_, Index) => {
    let Tier = 1;
    for (const Each of [2, 3, 4] as const) {
      if (D[TIER_KEYS[Each]].some((Gate) => { const At = Path.indexOf(Gate); return At !== -1 && At <= Index; })) Tier = Each;
    }
    return Tier;
  });
}

/** A number inside a rule's sentence. */
function Num({ value, onChange, label, decimals = false, wide = false }: { value: string; onChange: (Value: string) => void; label: string; decimals?: boolean; wide?: boolean }) {
  return (
    <input
      className={`math-input ad-cr-num${wide ? " is-wide" : ""}`}
      inputMode={decimals ? "decimal" : "numeric"}
      value={value}
      aria-label={label}
      onChange={(Event) => onChange(Event.target.value.replace(decimals ? /[^\d.]/g : /[^\d]/g, ""))}
    />
  );
}

/** One rule: what it is on the left, its sentence with the numbers on the right. */
function Rule({ name, help, children }: { name: string; help: ReactNode; children: ReactNode }) {
  return (
    <li className="ad-cr-rule">
      <div className="ad-cr-rule-text">
        <p className="ad-cr-rule-name">{name}</p>
        <p className="ad-cr-rule-help">{help}</p>
      </div>
      <div className="ad-cr-rule-value">{children}</div>
    </li>
  );
}

function Intro({ children }: { children: ReactNode }) {
  return <p className="ad-cr-intro">{children}</p>;
}

function OverviewView({ draft, setField }: { draft: RulesDraft; setField: (Key: NumberKey) => (Value: string) => void }) {
  const Budget = useQuery({ queryKey: [...KEY, "budget"], queryFn: getRewardBudget, staleTime: 30_000 });
  if (Budget.isLoading) return <LoadingState label="Loading the budget" />;
  if (Budget.error || !Budget.data) return <ErrorState message={apiErrorMessage(Budget.error)} />;
  const B = Budget.data;
  const Sources = (Value: typeof B.thisMonth) => [
    ["Practice sheets", Value.sheets],
    ["Mocks & assessments", Value.mocksAndAssessments],
    ["Milestones", Value.milestones],
  ] as const;
  return (
    <div className="grid gap-5">
      <Intro>Where the coins stand today, for real, active students. Rupee figures are estimates, using the coin value at the bottom of this page.</Intro>
      <div className="ad-cr-figures">
        <div className="ad-cr-figure">
          <span className="ad-cr-figure-label">Coins Students Hold</span>
          <strong><Coin size={20} /> {Coins_(B.held.coins)}</strong>
          <span className="ad-cr-figure-note">About {Rupees(B.held.rupees)} of rewards · {Plural(B.students, "student")}</span>
        </div>
        {([["Earned This Month", B.thisMonth], ["Earned Last Month", B.lastMonth]] as const).map(([Label, Value]) => (
          <div key={Label} className="ad-cr-figure">
            <span className="ad-cr-figure-label">{Label}</span>
            <strong>{Coins_(Value.total)}</strong>
            <dl className="ad-cr-split">
              {Sources(Value).map(([Name, Amount]) => (
                <div key={Name}><dt>{Name}</dt><dd>{Coins_(Amount)}</dd></div>
              ))}
            </dl>
          </div>
        ))}
      </div>
      <div className="grid gap-3">
        <h3 className="ad-cr-h3">Rewards By Tier</h3>
        <div className="overflow-x-auto">
          <table className="ad-cards w-full text-left text-sm">
            <thead>
              <tr>
                <th className="px-3 py-2">Tier</th>
                <th className="px-3 py-2">Opens At</th>
                <th className="px-3 py-2 text-right">Rewards</th>
                <th className="px-3 py-2 text-right">Students There</th>
                <th className="px-3 py-2 text-right">Could Unlock One Now</th>
              </tr>
            </thead>
            <tbody>
              {B.tiers.map((Row) => (
                <tr key={Row.tier} className="border-t border-slate-100 align-middle dark:border-slate-800">
                  <td className="ad-card-title px-3 py-3"><span className={`ad-cr-tier-tag is-t${Row.tier}`}>Tier {Row.tier}</span></td>
                  <td data-label="Opens At" className="px-3 py-3 font-bold">{Row.tier === 1 ? "The start" : Row.opensAt.join(" or ")}</td>
                  <td data-label="Rewards" className="px-3 py-3 text-right tabular-nums"><strong>{Row.items}</strong>{Row.lowest !== null ? <span className="ad-rw-sub"> · {Row.lowest === Row.highest ? Coins_(Row.lowest) : `${Coins_(Row.lowest)}–${Coins_(Row.highest ?? 0)}`}</span> : null}</td>
                  <td data-label="Students There" className="px-3 py-3 text-right font-bold tabular-nums">{Row.studentsOpen}</td>
                  <td data-label="Could Unlock One Now" className="px-3 py-3 text-right font-bold tabular-nums">{Row.canUnlockNow}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
      <ul className="ad-cr-rules">
        <Rule name="Value Of A Coin" help="Roughly what one coin costs you in rewards. Used only for the rupee figures above.">
          <span>₹</span><Num value={draft.rupeesPerCoin} onChange={setField("rupeesPerCoin")} label="Rupees per coin" decimals /><span>a coin</span>
        </Rule>
      </ul>
    </div>
  );
}

function SheetsView({ draft, setField }: { draft: RulesDraft; setField: (Key: NumberKey) => (Value: string) => void }) {
  const Examples: [string, number][] = [
    ["100%, on the day, fast", SheetPays(draft, 100, true, true)],
    [`${draft.sheetTopPercent || "—"}%`, SheetPays(draft, Number(draft.sheetTopPercent) || 0, false, false)],
    [`${draft.sheetGoodPercent || "—"}%`, SheetPays(draft, Number(draft.sheetGoodPercent) || 0, false, false)],
    [`${draft.sheetMinPercent || "—"}%`, SheetPays(draft, Number(draft.sheetMinPercent) || 0, false, false)],
    [`Below ${draft.sheetMinPercent || "—"}%`, 0],
  ];
  return (
    <div className="grid gap-5">
      <Intro>What a student earns for each practice sheet. Accuracy matters most; speed only counts with a top score.</Intro>
      <div className="ad-cr-split-layout">
        <ul className="ad-cr-rules">
          <Rule name="Coins For A Sheet" help="What every sheet pays once it reaches the minimum score.">
            <Num value={draft.sheetBase} onChange={setField("sheetBase")} label="Coins for a sheet" /><span>coins</span>
          </Rule>
          <Rule name="Minimum Score" help="Below this, a sheet pays nothing.">
            <Num value={draft.sheetMinPercent} onChange={setField("sheetMinPercent")} label="Minimum score" /><span>%</span>
          </Rule>
          <Rule name="Good Score" help="A good score multiplies the coins for the sheet.">
            <span>From</span><Num value={draft.sheetGoodPercent} onChange={setField("sheetGoodPercent")} label="Good score from" /><span>%, pays</span><Num value={draft.sheetGoodTimes} onChange={setField("sheetGoodTimes")} label="Good score pays times" decimals /><span>×</span>
          </Rule>
          <Rule name="Top Score" help="A top score multiplies them more.">
            <span>From</span><Num value={draft.sheetTopPercent} onChange={setField("sheetTopPercent")} label="Top score from" /><span>%, pays</span><Num value={draft.sheetTopTimes} onChange={setField("sheetTopTimes")} label="Top score pays times" decimals /><span>×</span>
          </Rule>
          <Rule name="On The Day It Opens" help="Extra for finishing a scheduled sheet on the day it opens.">
            <span>+</span><Num value={draft.sheetOnTime} onChange={setField("sheetOnTime")} label="On the day bonus" /><span>coins</span>
          </Rule>
          <Rule name="Speed" help={<>Extra for finishing quickly, only with a top score, so nobody is paid to rush.</>}>
            <span>+</span><Num value={draft.sheetSpeedCoins} onChange={setField("sheetSpeedCoins")} label="Speed bonus" /><span>coins within</span><Num value={draft.sheetSpeedTimeShare} onChange={setField("sheetSpeedTimeShare")} label="Within this share of the time" /><span>% of the time, with</span><Num value={draft.sheetSpeedMinPercent} onChange={setField("sheetSpeedMinPercent")} label="Speed needs this score" /><span>%+</span>
          </Rule>
        </ul>
        <aside className="ad-cr-preview" aria-label="What a sheet pays">
          <p className="ad-cr-preview-title">What A Sheet Pays</p>
          <ul>
            {Examples.map(([Label, Value]) => (
              <li key={Label}><span>{Label}</span><strong><Coin size={15} /> {Value}</strong></li>
            ))}
          </ul>
          <p className="ad-cr-preview-note">Doing a sheet again pays only what it adds over the best earlier try.</p>
        </aside>
      </div>
    </div>
  );
}

function MocksView({ draft, setField }: { draft: RulesDraft; setField: (Key: NumberKey) => (Value: string) => void }) {
  return (
    <div className="grid gap-5">
      <Intro>A flat amount for passing a mock or an assessment, paid once. Taking it again doesn&apos;t pay again.</Intro>
      <ul className="ad-cr-rules">
        <Rule name="A Mock Passed" help="Once per mock.">
          <Num value={draft.mockCoins} onChange={setField("mockCoins")} label="Coins for a mock passed" /><span>coins with</span><Num value={draft.mockMinPercent} onChange={setField("mockMinPercent")} label="Mock pass mark" /><span>% or more</span>
        </Rule>
        <Rule name="An Assessment Passed" help="Once per assessment.">
          <Num value={draft.assessmentCoins} onChange={setField("assessmentCoins")} label="Coins for an assessment passed" /><span>coins with</span><Num value={draft.assessmentMinPercent} onChange={setField("assessmentMinPercent")} label="Assessment pass mark" /><span>% or more</span>
        </Rule>
      </ul>
      <p className="ad-cr-aside-note">The bigger rewards for mocks and levels are in Milestones: top places in a mock, and a level passed.</p>
    </div>
  );
}

function MilestonesView({ draft, setField }: { draft: RulesDraft; setField: (Key: NumberKey) => (Value: string) => void }) {
  return (
    <div className="grid gap-5">
      <Intro>The big coins, for real progress. Each one is paid once, the moment it is reached.</Intro>
      <ul className="ad-cr-rules">
        <Rule name="Lesson Mastered" help="When every sheet of a lesson reaches the mark.">
          <Num value={draft.lessonCoins} onChange={setField("lessonCoins")} label="Coins for a lesson mastered" /><span>coins, every sheet at</span><Num value={draft.lessonMinPercent} onChange={setField("lessonMinPercent")} label="Lesson mastered mark" /><span>%+</span>
        </Rule>
        <Rule name="Steady Weeks" help="Every sheet scheduled that week, done on the day it opens. A week with nothing scheduled doesn't break the run.">
          <Num value={draft.steadyCoins} onChange={setField("steadyCoins")} label="Coins for steady weeks" /><span>coins for</span><Num value={draft.steadyWeeks} onChange={setField("steadyWeeks")} label="Steady weeks in a row" /><span>weeks in a row</span>
        </Rule>
        <Rule name="Level Passed" help="When a student is promoted after their level assessment.">
          <Num value={draft.levelCoins} onChange={setField("levelCoins")} label="Coins for a level passed" wide /><span>coins, or</span><Num value={draft.levelHighCoins} onChange={setField("levelHighCoins")} label="Coins for a high score" wide /><span>with</span><Num value={draft.levelHighPercent} onChange={setField("levelHighPercent")} label="High score mark" /><span>%+</span>
        </Rule>
        <Rule name="Top Places In A Mock" help="Paid to each of the top places when the mock closes.">
          <Num value={draft.mockTopCoins} onChange={setField("mockTopCoins")} label="Coins for a top place" /><span>coins to the top</span><Num value={draft.mockTopPlaces} onChange={setField("mockTopPlaces")} label="How many top places" />
        </Rule>
        <Rule name="When Top Places Count" help="So a mock only a few students took doesn't pay everyone.">
          <span>At least</span><Num value={draft.mockTopMinStudents} onChange={setField("mockTopMinStudents")} label="Fewest students" /><span>students, and</span><Num value={draft.mockTopMinPercent} onChange={setField("mockTopMinPercent")} label="Lowest score for a top place" /><span>%+</span>
        </Rule>
      </ul>
    </div>
  );
}

function TiersView({ draft, data, toggle }: { draft: RulesDraft; data: CoinRulesPayload; toggle: (Tier: 2 | 3 | 4, Code: string) => void }) {
  const Budget = useQuery({ queryKey: [...KEY, "budget"], queryFn: getRewardBudget, staleTime: 30_000 });
  const [Editing, SetEditing] = useState<2 | 3 | 4 | null>(null);
  const ByTier = new Map((Budget.data?.tiers ?? []).map((Row) => [Row.tier, Row]));
  const Summary = (Tier: number) => {
    const Row = ByTier.get(Tier);
    if (!Row) return null;
    if (!Row.items) return "No rewards yet";
    const Prices = Row.lowest === Row.highest ? Coins_(Row.lowest ?? 0) : `${Coins_(Row.lowest ?? 0)}–${Coins_(Row.highest ?? 0)}`;
    return `${Plural(Row.items, "reward")} · ${Prices} coins`;
  };
  return (
    <div className="grid gap-5">
      <Intro>Rewards come in four tiers, so the best ones wait for the senior levels. Tier 1 is open to everyone; each other tier opens when a student reaches one of its levels. Pick a reward&apos;s tier in the Catalogue.</Intro>
      <ul className="ad-cr-tiers">
        <li className="ad-cr-tier-card">
          <div className="ad-cr-tier-head">
            <span className="ad-cr-tier-tag is-t1">Tier 1</span>
            <span className="ad-rw-sub">{Summary(1)}</span>
          </div>
          <p className="ad-cr-tier-opens">Open from the start</p>
        </li>
        {([2, 3, 4] as const).map((Tier) => {
          const Gates = draft[TIER_KEYS[Tier]];
          return (
            <li key={Tier} className="ad-cr-tier-card">
              <div className="ad-cr-tier-head">
                <span className={`ad-cr-tier-tag is-t${Tier}`}>Tier {Tier}</span>
                <span className="ad-rw-sub">{Summary(Tier)}</span>
                <button type="button" className="math-role-action-button ad-cr-change h-8 px-3" onClick={() => SetEditing(Editing === Tier ? null : Tier)} aria-expanded={Editing === Tier}>
                  {Editing === Tier ? <><Check size={14} /> Done</> : <><Pencil size={14} /> Change</>}
                </button>
              </div>
              <p className="ad-cr-tier-opens">Opens at {Gates.length ? Gates.map((Code, Index) => <span key={Code}>{Index ? " or " : ""}<strong>{Code}</strong></span>) : <strong>no level yet</strong>}</p>
              {Editing === Tier ? (
                <div className="ad-cr-pick" role="group" aria-label={`Levels tier ${Tier} opens at`}>
                  {data.levels.map((Level) => {
                    const On = Gates.includes(Level.code);
                    return (
                      <button key={Level.code} type="button" className={`ad-rw-quick ${On ? "is-on" : ""}`} aria-pressed={On} onClick={() => toggle(Tier, Level.code)} title={Level.name}>
                        {Level.code}
                      </button>
                    );
                  })}
                  <span className="ad-rw-hint">Pick one level on each path where this tier should open. Levels after it open too.</span>
                </div>
              ) : null}
            </li>
          );
        })}
      </ul>
      <div className="grid gap-3">
        <h3 className="ad-cr-h3">On Each Path</h3>
        <p className="ad-rw-hint">How the tiers you&apos;ve picked open along each path, from a student&apos;s first level to the last.</p>
        <div className="ad-cr-paths">
          {data.paths.map((Path) => {
            const Tiers = PathTiers(Path, draft);
            return (
              <ol key={Path.join(">")} className="ad-cr-path" aria-label={`Path from ${Path[0]}`}>
                {Path.map((Code, Index) => (
                  <li key={Code} className={`ad-cr-step is-t${Tiers[Index]}`}>
                    <span className="ad-cr-step-code">{Code}</span>
                    {Index === 0 || Tiers[Index] !== Tiers[Index - 1] ? <span className="ad-cr-step-tier">Tier {Tiers[Index]}</span> : <span className="ad-cr-step-tier is-quiet">&nbsp;</span>}
                  </li>
                ))}
              </ol>
            );
          })}
        </div>
        <div className="ad-cr-legend" aria-hidden="true">
          {[1, 2, 3, 4].map((Tier) => <span key={Tier}><i className={`is-t${Tier}`} /> Tier {Tier}</span>)}
        </div>
      </div>
    </div>
  );
}

function CoinRulesTab() {
  const Client = useQueryClient();
  const Query_ = useQuery({ queryKey: [...KEY, "coin-rules"], queryFn: getCoinRules });
  const Params = useSearchParams();
  const [View, SetViewState] = useState<RulesView>(() => {
    const Wanted = Params.get("rules");
    return RULES_VIEWS.some(([Key]) => Key === Wanted) ? (Wanted as RulesView) : "overview";
  });
  const [Draft, SetDraft] = useState<RulesDraft | null>(null);
  const [Error, SetError] = useState<string | null>(null);
  const [Saved, SetSaved] = useState(false);
  const TabsRef = useRef<HTMLDivElement>(null);
  useEffect(() => { if (Query_.data && !Draft) SetDraft(ToDraft(Query_.data.rules)); }, [Query_.data, Draft]);
  // on a narrow screen the sub-tabs scroll sideways: keep the chosen one in
  // sight (only the strip scrolls, never the page)
  const Ready = Boolean(Draft);
  useEffect(() => {
    const Strip = TabsRef.current;
    const On = Strip?.querySelector<HTMLElement>(".ad-cr-subtab.is-on");
    if (!Strip || !On) return;
    const Left = On.offsetLeft; // the strip is position: relative, so this is from its left edge
    if (Left < Strip.scrollLeft || Left + On.offsetWidth > Strip.scrollLeft + Strip.clientWidth) Strip.scrollLeft = Math.max(0, Left - 12);
  }, [View, Ready]);
  const Save = useMutation({
    mutationFn: (D: RulesDraft) => saveCoinRules(FromDraft(D)),
    onSuccess: (Data: CoinRulesPayload) => {
      Client.setQueryData([...KEY, "coin-rules"], Data);
      Client.invalidateQueries({ queryKey: [...KEY, "budget"] });
      Client.invalidateQueries({ queryKey: [...KEY, "items"] });
      SetDraft(ToDraft(Data.rules));
      SetSaved(true);
    },
    onError: (Problem) => SetError(apiErrorMessage(Problem)),
  });
  if (Query_.isLoading || !Draft) return Query_.error ? <ErrorState message={apiErrorMessage(Query_.error)} /> : <LoadingState label="Loading the coin rules" />;
  const Data = Query_.data!;
  const SetView = (Next: RulesView) => {
    SetViewState(Next);
    const Url = new URL(window.location.href);
    Url.searchParams.set("rules", Next);
    window.history.replaceState(null, "", `${Url.pathname}${Url.search}`);
  };
  const SetField = (Key: NumberKey) => (Value: string) => { SetSaved(false); SetError(null); SetDraft((Current) => (Current ? { ...Current, [Key]: Value } : Current)); };
  const Toggle = (Tier: 2 | 3 | 4, Code: string) => {
    SetSaved(false);
    SetError(null);
    SetDraft((Current) => {
      if (!Current) return Current;
      const Key = TIER_KEYS[Tier];
      const List = Current[Key].includes(Code) ? Current[Key].filter((Each) => Each !== Code) : [...Current[Key], Code];
      return { ...Current, [Key]: List };
    });
  };
  const Saved_ = JSON.stringify(FromDraft(ToDraft(Data.rules)));
  const Changed = JSON.stringify(FromDraft(Draft)) !== Saved_;
  const AtStart = JSON.stringify(FromDraft(Draft)) === JSON.stringify(FromDraft(ToDraft(Data.defaults)));
  const Since = Data.milestonesFrom ? IndiaTime(Data.milestonesFrom, false) : null;
  const Props = { draft: Draft, setField: SetField };

  return (
    <div className="ad-cr">
      <SectionHead
        title="Coin Rules"
        description={<>How students earn MathCoins, and when each tier of rewards opens. A change counts from the moment you save it; coins already earned stay as they are.{Since ? ` Milestones count from ${Since}.` : ""}</>}
        action={!AtStart ? (
          <button type="button" className="math-button-secondary inline-flex items-center gap-2" onClick={() => { SetSaved(false); SetError(null); SetDraft(ToDraft(Data.defaults)); }}>
            <RotateCcw size={16} /> Starting Rules
          </button>
        ) : undefined}
      />

      <div ref={TabsRef} className="ad-cr-subtabs" role="tablist" aria-label="Coin rules">
        {RULES_VIEWS.map(([Key, Label]) => (
          <button key={Key} type="button" role="tab" aria-selected={View === Key} className={`ad-cr-subtab${View === Key ? " is-on" : ""}`} onClick={() => SetView(Key)}>
            {Label}
          </button>
        ))}
      </div>

      <div role="tabpanel" className="ad-cr-panel">
        {View === "overview" ? <OverviewView {...Props} /> : null}
        {View === "sheets" ? <SheetsView {...Props} /> : null}
        {View === "mocks" ? <MocksView {...Props} /> : null}
        {View === "milestones" ? <MilestonesView {...Props} /> : null}
        {View === "tiers" ? <TiersView draft={Draft} data={Data} toggle={Toggle} /> : null}
      </div>

      {Changed || Error ? (
        <div className="ad-cr-savebar" role="region" aria-label="Unsaved changes">
          <span className="ad-cr-savebar-text">{Error ? <span className="ad-cr-savebar-error">{Error}</span> : "You have unsaved changes."}</span>
          <span className="flex flex-wrap gap-2">
            <button type="button" className="math-button-secondary" onClick={() => { SetError(null); SetDraft(ToDraft(Data.rules)); }} disabled={Save.isPending}>Discard</button>
            <button type="button" className="math-button-primary inline-flex items-center gap-2" onClick={() => { SetError(null); Save.mutate(Draft); }} disabled={Save.isPending || !Changed}>
              {Save.isPending ? <Loader2 size={16} className="animate-spin" /> : <Check size={16} />} Save Changes
            </button>
          </span>
        </div>
      ) : Saved ? (
        <p className="ad-cr-saved" role="status"><Check size={15} /> Saved. Students earn by these rules from now on.{Data.updatedBy ? ` (${Data.updatedBy})` : ""}</p>
      ) : null}
    </div>
  );
}

// ---------- the page --------------------------------------------------------------------------

export function AdminRewardsPage() {
  const Params = useSearchParams();
  const [TabValue, SetTabValue] = useState<Tab>(() => (TABS.includes((Params.get("tab") ?? "") as Tab) ? (Params.get("tab") as Tab) : "prepare"));
  const Summary = useQuery({ queryKey: [...KEY, "summary"], queryFn: getRewardSummary, staleTime: 15_000 });
  const S = Summary.data;
  const SetTab = (Next: Tab) => {
    SetTabValue(Next);
    const Url = new URL(window.location.href);
    Url.searchParams.set("tab", Next);
    window.history.replaceState(null, "", `${Url.pathname}${Url.search}`);
  };
  const Tabs: [Tab, string, ReactNode][] = [
    ["prepare", `To Prepare${S?.toPrepare ? ` (${S.toPrepare})` : ""}`, <ClipboardList key="i" size={16} />],
    ["handover", `Hand Over${S?.ready ? ` (${S.ready})` : ""}`, <HandCoins key="i" size={16} />],
    ["history", "History", <History key="i" size={16} />],
    ["catalogue", "Catalogue", <Gift key="i" size={16} />],
    ["coins", "Student Coins", <Coins key="i" size={16} />],
    ["rules", "Coin Rules", <SlidersHorizontal key="i" size={16} />],
  ];

  return (
    <>
      <section className="math-hero math-slide-up">
        <div className="ad-hero-stack relative z-10">
          <div>
            <p className="math-block-header"><Gift size={14} />Student Rewards</p>
            <h1 className="math-title">Rewards</h1>
            <p className="math-subtitle">
              The rewards students unlock with their MathCoins: what to get ready, what to hand over at the centre, the catalogue they choose from, every student&apos;s coins, and the rules they earn by.
            </p>
          </div>
          <div className="ad-hero-tiles">
            <Metric label="To Prepare" value={S ? S.toPrepare : "—"} icon={<ClipboardList size={18} />} onClick={() => SetTab("prepare")} />
            <Metric label="Ready To Hand Over" value={S ? S.ready : "—"} icon={<PackageCheck size={18} />} onClick={() => SetTab("handover")} />
            <Metric label="Collected This Month" value={S ? S.collectedThisMonth : "—"} icon={<HandCoins size={18} />} onClick={() => SetTab("history")} />
            <Metric label="Coins With Students" value={S ? Coins_(S.coinsWithStudents) : "—"} icon={<Coins size={18} />} onClick={() => SetTab("coins")} />
          </div>
        </div>
      </section>

      <section className="mt-6 math-card p-5 sm:p-6">
        <div role="tablist" aria-label="Rewards views" className="flex min-w-0 flex-wrap gap-2">
          {Tabs.map(([Key, Label, Icon]) => (
            <button
              key={Key}
              type="button"
              role="tab"
              aria-selected={TabValue === Key}
              onClick={() => SetTab(Key)}
              className={`math-role-tab-button math-admin-tab-force inline-flex shrink-0 items-center gap-2 whitespace-nowrap rounded-2xl px-4 py-2.5 text-sm font-black transition ${TabValue === Key ? "is-active math-admin-tab-force-selected" : ""}`}
            >
              {Icon}{Label}
            </button>
          ))}
        </div>
        <div className="mt-6">
          {TabValue === "prepare" ? <PrepareTab /> : null}
          {TabValue === "handover" ? <HandOverTab /> : null}
          {TabValue === "history" ? <HistoryTab /> : null}
          {TabValue === "catalogue" ? <CatalogueTab /> : null}
          {TabValue === "coins" ? <CoinsTab /> : null}
          {TabValue === "rules" ? <CoinRulesTab /> : null}
        </div>
      </section>
    </>
  );
}
