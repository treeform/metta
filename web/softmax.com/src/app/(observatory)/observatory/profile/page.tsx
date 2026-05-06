import { config } from "@observatory/config";
import {
  PROFILE_TABS,
  buildEmbeddedProfileUrl,
  type ProfileTab,
} from "@observatory/lib/profile";

import { SurfaceEmbed } from "../SurfaceEmbed";
import { SurfaceNotConfigured, SurfacePageShell } from "../SurfacePageShell";

type ProfileSearchParams = {
  policyVersionId?: string | string[];
  tab?: string | string[];
};

export default async function ProfilePage(props: {
  searchParams: Promise<ProfileSearchParams>;
}) {
  if (!config.profileUrl) {
    return (
      <SurfaceNotConfigured
        serviceName="Profile"
        envVar="OBSERVATORY_PROFILE_URL"
      />
    );
  }

  const searchParams = await props.searchParams;
  const rawPolicyVersionId = searchParams.policyVersionId;
  const policyVersionId =
    typeof rawPolicyVersionId === "string" ? rawPolicyVersionId.trim() : "";
  const rawTab = searchParams.tab;
  const normalizedTab =
    typeof rawTab === "string" ? rawTab.trim().toLowerCase() : "";
  const tab = PROFILE_TABS.includes(normalizedTab as ProfileTab)
    ? (normalizedTab as ProfileTab)
    : undefined;

  const profileUrl = buildEmbeddedProfileUrl(config.profileUrl, {
    policyVersionId: policyVersionId || undefined,
    tab,
  });

  return (
    <SurfacePageShell>
      <SurfaceEmbed
        src={profileUrl}
        serviceName="Profile"
        iframeTitle="Policy Profile"
      />
    </SurfacePageShell>
  );
}
