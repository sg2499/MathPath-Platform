"use client";

// 2026-11-29 (WhatsApp Release 1): Payments > WhatsApp. Fee and payment
// messages to parents: Settings, Templates, Messages and Numbers.
import { FileText, MessageCircle, Settings, Users } from "lucide-react";

import { PaymentsSection } from "@/components/payments/PaymentsSection";
import { WhatsAppMessagesPanel, WhatsAppNumbersPanel, WhatsAppSettingsPanel, WhatsAppTemplatesPanel } from "@/components/payments/panels/WhatsAppPanels";

type Tab = "settings" | "templates" | "messages" | "numbers";

export default function WhatsAppSectionPage() {
  return (
    <PaymentsSection<Tab>
      title="WhatsApp"
      label="WhatsApp Sections"
      fallback="settings"
      tabs={[
        { key: "settings", label: "Settings", icon: <Settings size={16} /> },
        { key: "templates", label: "Templates", icon: <FileText size={16} /> },
        { key: "messages", label: "Messages", icon: <MessageCircle size={16} /> },
        { key: "numbers", label: "Parent Numbers", short: "Numbers", icon: <Users size={16} /> },
      ]}
      render={(tab) => (tab === "templates" ? <WhatsAppTemplatesPanel /> : tab === "messages" ? <WhatsAppMessagesPanel /> : tab === "numbers" ? <WhatsAppNumbersPanel /> : <WhatsAppSettingsPanel />)}
    />
  );
}
