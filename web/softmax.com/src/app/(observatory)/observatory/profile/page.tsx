import { config } from "@observatory/config";
import {
  buildEmbeddedProfileUrl,
  parseProfileTab,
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
  const policyVersionId = searchParams.policyVersionId;
  const tab = parseProfileTab(
    typeof searchParams.tab === "string" ? searchParams.tab : null,
  );

  const profileUrl = buildEmbeddedProfileUrl(config.profileUrl, {
    policyVersionId:
      typeof policyVersionId === "string" && policyVersionId.trim()
        ? policyVersionId
        : null,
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
