"use client";

import { MemberIntegrations } from "@/features/settings/member-integrations";
import { AppSettingsPanel } from "@/features/settings/app-settings-panel";
import { NotificationDeliveryPanel } from "@/features/settings/notification-settings-panel";
import { AccountSettings } from "@/features/settings/account-settings";
import { useMember } from "@/components/member";
import { DesignChoice } from "@/components/ui/ui-mode-provider";
import { SettingsFrame, useSettingsLocation } from "@/features/settings/settings-frame";
import { SettingsPanel } from "@/features/settings/settings-panel";

export default function SettingsPage() {
  const member = useMember();
  const { area, hash } = useSettingsLocation();
  if (!member) return <div className="space-y-4"><DesignChoice/><SettingsPanel/></div>;
  return <SettingsFrame>
    {hash === "#meldungen" ? <div className="space-y-4">
      <a className="app-button" href="#notifications">Versandzeiten und Regeln</a>
      <NotificationDeliveryPanel settingsDirty={false}/>
    </div> : area.id === "design" ? <DesignChoice/> :
      area.id === "app" ? <AppSettingsPanel/> :
      area.id === "account" ? <AccountSettings/> :
      area.id === "keys" ? <MemberIntegrations/> :
      <SettingsPanel key={area.id} section={area.id} showWeights={hash === "#assessment-weights"}/>}
  </SettingsFrame>;
}
