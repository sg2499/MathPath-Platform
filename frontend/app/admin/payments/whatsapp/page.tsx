"use client";

// 2026-11-29 (WhatsApp Release 1): Payments > WhatsApp. Messages to parents.
// 2026-12-01: five tabs, one job each. The ?tab= keys "templates" and
// "messages" are kept for Automatic Messages and Message Log so older links
// still land on the right tab.
import { FileText, MessageCircle, Send, Settings, Users } from "lucide-react";

import { PaymentsSection } from "@/components/payments/PaymentsSection";
import {
  WhatsAppAutomaticPanel, WhatsAppMessagesPanel, WhatsAppNumbersPanel, WhatsAppSendPanel, WhatsAppSettingsPanel,
} from "@/components/payments/panels/WhatsAppPanels";

type Tab = "settings" | "templates" | "send" | "messages" | "numbers";

export default function WhatsAppSectionPage() {
  return (
    <PaymentsSection<Tab>
      title="WhatsApp"
      label="WhatsApp Sections"
      fallback="settings"
      tabs={[
        { key: "settings", label: "Settings", icon: <Settings size={16} /> },
        { key: "templates", label: "Automatic Messages", short: "Automatic", icon: <FileText size={16} /> },
        { key: "send", label: "Send To Parents", short: "Send", icon: <Send size={16} /> },
        { key: "messages", label: "Message Log", short: "Log", icon: <MessageCircle size={16} /> },
        { key: "numbers", label: "Parent Numbers", short: "Numbers", icon: <Users size={16} /> },
      ]}
      render={(tab) =>
        tab === "templates" ? <WhatsAppAutomaticPanel />
          : tab === "send" ? <WhatsAppSendPanel />
            : tab === "messages" ? <WhatsAppMessagesPanel />
              : tab === "numbers" ? <WhatsAppNumbersPanel />
                : <WhatsAppSettingsPanel />
      }
    />
  );
}
