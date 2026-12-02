"use client";

// 2026-10-08 (Payments Phase 4): Collections section.
// 2026-10-09 (Phase 5): the Online Payments tab.
// 2026-10-09 (revamp R2): the Day Close tab.
// 2026-10-09 (revamp R4): the Follow-ups tab.
// 2026-12-02: the UPI And Bank Payments tab.
import { DayClosePanel } from "@/components/payments/panels/DayClosePanel";
import { FollowUpsPanel } from "@/components/payments/panels/FollowUpsPanel";
import { OnlinePaymentsPanel } from "@/components/payments/panels/OnlinePaymentsPanel";
import { PaymentsPanel } from "@/components/payments/panels/PaymentsPanel";
import { StudentFeesPanel } from "@/components/payments/panels/StudentFeesPanel";
import { UpiBankPaymentsPanel } from "@/components/payments/panels/UpiBankPaymentsPanel";
import { PaymentsSection } from "@/components/payments/PaymentsSection";
import { CalendarCheck, CreditCard, HandCoins, Landmark, PhoneCall, UserRound } from "lucide-react";

type Tab = "student-fees" | "payments" | "upi-bank" | "follow-ups" | "online" | "day-close";

export default function CollectionsSectionPage() {
  return (
    <PaymentsSection<Tab>
      title="Collections"
      label="Collections Sections"
      fallback="student-fees"
      tabs={[
        { key: "student-fees", label: "Student Fees", icon: <UserRound size={16} /> },
        { key: "payments", label: "Payments", icon: <HandCoins size={16} /> },
        { key: "upi-bank", label: "UPI And Bank Payments", short: "UPI & Bank", icon: <Landmark size={16} /> },
        { key: "follow-ups", label: "Follow-ups", icon: <PhoneCall size={16} /> },
        { key: "online", label: "Online Payments", short: "Online", icon: <CreditCard size={16} /> },
        { key: "day-close", label: "Day Close", icon: <CalendarCheck size={16} /> },
      ]}
      render={(tab) => (tab === "payments" ? <PaymentsPanel /> : tab === "upi-bank" ? <UpiBankPaymentsPanel /> : tab === "online" ? <OnlinePaymentsPanel /> : tab === "day-close" ? <DayClosePanel /> : tab === "follow-ups" ? <FollowUpsPanel /> : <StudentFeesPanel />)}
    />
  );
}
