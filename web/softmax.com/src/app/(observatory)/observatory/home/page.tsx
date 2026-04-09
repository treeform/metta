import { Metadata } from "next";
import Link from "next/link";
import { ReactNode } from "react";

import { AgentPromptCard, PromptCopyCard } from "@/components/PromptCopyCard";
import { auth } from "@/lib/auth";
import { loadUserById } from "@/lib/user";
import { InkSection } from "@observatory/components/InkSection";
import { StandardPageLayout } from "@observatory/components/layouts/StandardPageLayout";
import { MyDashboardContent } from "@observatory/components/MyDashboardContent";
import type { MyHomeSummary, SeasonSummary } from "@observatory/lib/repo";
import { getRepo } from "@observatory/lib/repo/server";
import {
  myPoliciesRoute,
  policyRoute,
  seasonLeaderboardRoute,
  seasonRoute,
  tournamentRoute,
} from "@observatory/lib/routes";
import {
  formatRelativeTime,
  formatRelativeTimeLong,
} from "@observatory/utils/datetime";

import { ScrollAnchorLink } from "./ScrollAnchorLink";

const README_URL = "https://github.com/Metta-AI/cogames/blob/main/README.md";
const INSTALL_COMMAND = "pip install cogames";
const FONT_URL =
  "https://fonts.googleapis.com/css2?family=Merriweather:ital,opsz,wght@0,18..144,300..900;1,18..144,300..900&family=Merriweather+Sans:ital,wght@0,300..800;1,300..800&display=swap";

function formatPolicyName(name: string | null, version: number | null) {
  const policyName = name?.trim() || "Unnamed policy";
  return version !== null ? `${policyName}:v${version}` : policyName;
}

function getFirstName(name: string | null | undefined) {
  const trimmed = name?.trim();
  if (!trimmed) return "there";
  return trimmed.split(/\s+/)[0] || "there";
}

function seasonMode(
  tournamentType: SeasonSummary["tournament_type"],
): "freeplay" | "tournament" {
  return tournamentType === "freeplay" ? "freeplay" : "tournament";
}

function buildPolicyDetailHref(
  policyName: string | null | undefined,
  params: { version?: number | null },
) {
  return policyName
    ? policyRoute({
        policyName,
        version: params.version,
      })
    : myPoliciesRoute();
}

const homeCardClassName = "bg-surface rounded-xl";
const homeCardShadowStyle = {
  boxShadow: "0 8px 18px rgba(0, 0, 0, 0.06)",
} satisfies React.CSSProperties;

function GetStartedCard({
  icon,
  title,
  accentColor,
  children,
}: {
  icon: ReactNode;
  title: string;
  accentColor: string;
  children: ReactNode;
}) {
  return (
    <section
      className={`${homeCardClassName} px-3.5 py-3`}
      style={homeCardShadowStyle}
    >
      <div className="min-w-0 space-y-1.5">
        <div
          className="flex items-center gap-2.5"
          style={{ color: accentColor }}
        >
          <div
            aria-hidden="true"
            style={{ width: "2rem", height: "2rem", strokeWidth: 1.95 }}
          >
            {icon}
          </div>
          <p
            className="m-0 leading-none font-semibold"
            style={{
              font: "700 clamp(1.12rem, 2.2vw, 1.32rem)/1.02 'Merriweather Sans', sans-serif",
            }}
          >
            {title}
          </p>
        </div>
        <div className="min-w-0 space-y-3">{children}</div>
      </div>
    </section>
  );
}

function AgentSquiggleIcon() {
  return (
    <svg
      viewBox="0 0 32 32"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      style={{ width: "100%", height: "100%" }}
    >
      <path
        d="M10.2 9.2c2-1.5 9.2-1.5 11.3-.1 1.8 1.2 2.5 2.9 2.5 5.6v3c0 2.8-.9 4.7-3 5.6-2 .8-8.4.8-10.5 0-2.2-.9-3.1-2.7-3.1-5.6v-2.9c0-2.8.8-4.5 2.8-5.6Z"
        stroke="currentColor"
        strokeWidth="1.7"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path
        d="M16.2 4.4c0 1.4 0 2.6.1 3.6"
        stroke="currentColor"
        strokeWidth="1.7"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path
        d="M12.5 14.8c.6-.5 1.4-.7 2.1-.7"
        stroke="currentColor"
        strokeWidth="1.7"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path
        d="M18.6 14.6c.4-.4 1-.6 1.6-.5"
        stroke="currentColor"
        strokeWidth="1.7"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path
        d="M12.7 20.2c1.2 1.1 5.4 1 6.8-.1"
        stroke="currentColor"
        strokeWidth="1.7"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path
        d="M8.2 12.8c-.6.1-1.3.5-1.7 1"
        stroke="currentColor"
        strokeWidth="1.7"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path
        d="M24 13.2c.5.1 1.1.5 1.4 1"
        stroke="currentColor"
        strokeWidth="1.7"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

function HumanSquiggleIcon() {
  return (
    <svg
      viewBox="0 0 32 32"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      style={{ width: "100%", height: "100%" }}
    >
      <path
        d="M16.2 4.6c4-.1 6.9 3.1 6.5 7.1-.4 3.7-3.2 6.4-6.7 6.2-3.9-.1-6.6-3.3-6.3-7.1.3-3.5 3.1-6.1 6.5-6.2Z"
        stroke="currentColor"
        strokeWidth="1.7"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path
        d="M10.1 26c.8-3.8 3.2-6.4 6.2-6.6 3.6-.2 6.2 2.2 7.3 6"
        stroke="currentColor"
        strokeWidth="1.7"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path
        d="M11.9 7.5c.8-1.2 2.2-2 3.9-2.2"
        stroke="currentColor"
        strokeWidth="1.7"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path
        d="M13.1 22.1c.9.7 2 .9 3.2.9 1.5 0 2.6-.4 3.6-1.1"
        stroke="currentColor"
        strokeWidth="1.7"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

export default async function HomePage() {
  const session = await auth();
  const userId = session?.user?.id;
  if (!userId) {
    throw new Error("Expected authenticated Softmax Dashboard user");
  }

  const repo = await getRepo();
  const [currentUser, seasons, dashboard] = await Promise.all([
    loadUserById(userId),
    repo.getSeasons(),
    repo.getMyDashboard(),
  ]);

  if (dashboard.policies.length > 0) {
    return (
      <StandardPageLayout>
        <div className="space-y-1">
          <h1 className="text-foreground text-2xl font-semibold">
            My Dashboard
          </h1>
          <p className="text-foreground-muted text-sm">
            Your policies, rankings, and recent match activity
          </p>
        </div>
        <MyDashboardContent dashboard={dashboard} />
      </StandardPageLayout>
    );
  }
  const homeSummary: MyHomeSummary = await repo.getMyHomeSummary();
  const firstName = getFirstName(currentUser?.name ?? session.user?.name);
  const hasSubmission = homeSummary.has_submission;
  const ownedPolicyCount = homeSummary.owned_policy_count;
  const bestPolicy = homeSummary.best_policy;
  const latestUploadedPolicy = homeSummary.latest_uploaded_policy;
  const visibleSeasons = seasons.filter(
    (season: SeasonSummary) => season.public,
  );
  const seasonByName = new Map(
    seasons.map((season: SeasonSummary) => [season.name, season]),
  );
  const currentSeasonName =
    homeSummary.current_season_name ??
    visibleSeasons.find((season: SeasonSummary) => season.is_default)?.name ??
    visibleSeasons[0]?.name ??
    null;
  const currentSeason =
    (currentSeasonName ? seasonByName.get(currentSeasonName) : null) ?? null;
  const bestPolicyView = bestPolicy
    ? (() => {
        const tournamentType =
          seasonByName.get(bestPolicy.season_name)?.tournament_type ??
          "freeplay";
        const mode = seasonMode(tournamentType);
        const seasonHref = seasonRoute(bestPolicy.season_ref, { mode });
        return {
          title: bestPolicy.canonical
            ? bestPolicy.season_display_name
            : `${bestPolicy.season_display_name} v${bestPolicy.season_version}`,
          seasonHref,
          rankHref:
            tournamentType === "team"
              ? seasonLeaderboardRoute(bestPolicy.season_ref, { mode })
              : seasonHref,
        };
      })()
    : null;
  const starterUploadCommand =
    'cogames upload --policy "class=cogames.policy.starter_agent.StarterPolicy" --name "$USER.my-first-policy"';

  const currentSeasonMatches = currentSeason
    ? await repo.getSeasonMatches(currentSeason.name, { limit: 24 })
    : [];

  const recentEntries = homeSummary.recent_current_season_entries ?? [];
  const recentMatches = [...currentSeasonMatches]
    .sort((left, right) => right.created_at.localeCompare(left.created_at))
    .slice(0, 4);
  const recentEvents = [
    ...recentEntries.map((entry) => {
      return {
        id: `entry-${entry.policy_version_id}`,
        type: "entry" as const,
        timestamp: entry.entered_at,
        href: buildPolicyDetailHref(entry.policy_name, {
          version: entry.policy_version,
        }),
        content: (
          <>
            <div className="text-foreground text-sm leading-tight font-medium break-words">
              {formatPolicyName(entry.policy_name, entry.policy_version)}
            </div>
            <div className="text-foreground-muted mt-0.5 text-sm leading-tight">
              entered {currentSeason?.display_name}
            </div>
          </>
        ),
      };
    }),
    ...recentMatches.map((match) => ({
      id: `match-${match.id}`,
      type: "match" as const,
      timestamp: match.created_at,
      href: currentSeason
        ? seasonLeaderboardRoute(currentSeason.name, {
            mode: seasonMode(currentSeason.tournament_type),
          })
        : tournamentRoute(),
      content: (
        <>
          <div className="text-foreground text-sm leading-tight font-medium break-words">
            {match.players
              .map((player) =>
                formatPolicyName(player.policy.name, player.policy.version),
              )
              .join(" vs ")}
          </div>
          <div className="text-foreground-muted mt-0.5 text-sm leading-tight">
            {match.status === "completed" ? "played" : "started"} in{" "}
            {match.pool_name}
          </div>
        </>
      ),
    })),
  ].sort((left, right) => right.timestamp.localeCompare(left.timestamp));

  return (
    <StandardPageLayout>
      <style>{`
        @import url('${FONT_URL}');

        .ias-link {
          color: var(--fg) !important;
          text-decoration: none;
          line-height: 1;
          padding-bottom: .06em;
          position: relative;
          display: inline-block;
          transition: color 0.1s;
          vertical-align: baseline;
        }
        .ias-link:visited {
          color: var(--fg) !important;
        }
        .ias-link::after {
          content: "";
          position: absolute;
          left: 0;
          right: 0;
          bottom: -.03em;
          height: .24em;
          background-color: currentColor;
          -webkit-mask: url('/Assets/ul.svg') no-repeat bottom / 100% 100%;
          mask: url('/Assets/ul.svg') no-repeat bottom / 100% 100%;
          transition: background-color 0.1s, transform 0.1s;
          transform-origin: bottom;
        }
        .ias-link:hover {
          color: var(--accent) !important;
        }
        .ias-link:hover::after {
          background-color: currentColor;
          transform: scaleY(1.05);
        }
        .dark .ias-link:hover {
          color: var(--accent-strong) !important;
        }
      `}</style>
      <div className="bg-background -mx-6 -my-6 px-6 py-6">
        <div className="space-y-8">
          <h1 className="text-foreground max-w-6xl text-[1.65rem] leading-[1] font-semibold md:text-[2.1rem]">
            Hi{" "}
            <Link href="/observatory/account" className="ias-link">
              {firstName}
            </Link>
            .{" "}
            {ownedPolicyCount === 0 ? (
              <>
                You have no policies. Get started using the{" "}
                <ScrollAnchorLink href="#get-started" className="ias-link">
                  instructions
                </ScrollAnchorLink>{" "}
                below.
              </>
            ) : (
              <>
                You have{" "}
                <Link href={myPoliciesRoute()} className="ias-link">
                  {ownedPolicyCount}
                </Link>{" "}
                {ownedPolicyCount === 1 ? "policy" : "policies"}.{" "}
                {bestPolicy && bestPolicyView ? (
                  <>
                    Your highest-ranked policy is{" "}
                    <Link
                      href={buildPolicyDetailHref(bestPolicy.policy_name, {
                        version: bestPolicy.policy_version,
                      })}
                      className="ias-link"
                    >
                      {formatPolicyName(
                        bestPolicy.policy_name,
                        bestPolicy.policy_version,
                      )}
                    </Link>
                    , which ranks{" "}
                    <Link
                      href={bestPolicyView.rankHref}
                      title={bestPolicyView.title}
                      className="ias-link"
                    >
                      #{bestPolicy.rank}
                    </Link>{" "}
                    in{" "}
                    <Link
                      href={bestPolicyView.seasonHref}
                      className="ias-link"
                      title={bestPolicyView.title}
                    >
                      {bestPolicyView.title}
                    </Link>
                    .
                  </>
                ) : null}
                {latestUploadedPolicy ? (
                  <>
                    {" "}
                    You last uploaded{" "}
                    <Link
                      href={buildPolicyDetailHref(
                        latestUploadedPolicy.policy_name,
                        {
                          version: latestUploadedPolicy.policy_version,
                        },
                      )}
                      className="ias-link"
                    >
                      {formatPolicyName(
                        latestUploadedPolicy.policy_name,
                        latestUploadedPolicy.policy_version,
                      )}
                    </Link>{" "}
                    {formatRelativeTimeLong(latestUploadedPolicy.created_at)}.
                  </>
                ) : null}
              </>
            )}
          </h1>
          <div className="grid gap-8 md:grid-cols-[minmax(0,1fr)_20rem] md:items-start xl:grid-cols-[minmax(0,1fr)_24rem]">
            <div className="space-y-6">
              <InkSection
                numeral="I."
                title="Get Started"
                id="get-started"
                defaultOpen={!hasSubmission}
              >
                <section className="p-0">
                  <div className="space-y-3">
                    <GetStartedCard
                      icon={<AgentSquiggleIcon />}
                      title="With an AI coding agent"
                      accentColor="#CF675A"
                    >
                      <div className="space-y-4">
                        <p className="text-foreground m-0 text-sm">
                          If you are using Codex, Cursor, OpenClaw, or another
                          coding agent, just tell it:
                        </p>
                        <div className="pt-2">
                          <AgentPromptCard />
                        </div>
                      </div>
                    </GetStartedCard>

                    <GetStartedCard
                      icon={<HumanSquiggleIcon />}
                      title="As a human, manually"
                      accentColor="#308E63"
                    >
                      <div className="space-y-3">
                        <div className="space-y-1.5">
                          <p className="text-foreground m-0 text-sm">
                            1. Install CLI
                          </p>
                          <PromptCopyCard text={INSTALL_COMMAND} />
                        </div>

                        <div className="space-y-1.5">
                          <p className="text-foreground m-0 text-sm">
                            2. Login with CLI
                          </p>
                          <PromptCopyCard text="cogames login" />
                        </div>

                        <div className="space-y-1.5">
                          <p className="text-foreground m-0 text-sm">
                            3. Submit a policy
                          </p>
                          <PromptCopyCard text={starterUploadCommand} />
                        </div>

                        <div className="space-y-1.5">
                          <p className="text-foreground m-0 text-sm">
                            4. Check the{" "}
                            <Link
                              href={
                                currentSeason
                                  ? seasonLeaderboardRoute(currentSeason.name, {
                                      mode: seasonMode(
                                        currentSeason.tournament_type,
                                      ),
                                    })
                                  : tournamentRoute()
                              }
                              className="ias-link"
                            >
                              leaderboard
                            </Link>
                            .
                          </p>
                        </div>

                        <div className="space-y-1.5">
                          <p className="text-foreground m-0 text-sm">
                            5. Read the{" "}
                            <Link
                              href={README_URL}
                              target="_blank"
                              rel="noreferrer"
                              className="ias-link"
                            >
                              README
                            </Link>
                            .
                          </p>
                        </div>
                      </div>
                    </GetStartedCard>
                  </div>
                </section>
              </InkSection>

              <InkSection numeral="II." title="How It Works">
                <section className="p-0">
                  <div className="mt-0 space-y-1">
                    <div
                      className="bg-surface rounded-xl p-4"
                      style={{ boxShadow: "0 8px 18px rgba(0, 0, 0, 0.06)" }}
                    >
                      <div
                        className="text-foreground"
                        style={{
                          font: "700 clamp(1.12rem, 2.2vw, 1.32rem)/1.02 'Merriweather Sans', sans-serif",
                        }}
                      >
                        1. Players submit policies to a season.
                      </div>
                      <p className="text-foreground-muted m-0 mt-2 text-sm">
                        Seasons have multiple stages. Policies that do well
                        enough in each stage advance to the next one.
                      </p>
                    </div>

                    <div className="text-foreground-muted flex items-center justify-center gap-2 py-0 text-sm font-medium">
                      <span className="h-px flex-1 bg-current/20" />
                      <span className="text-lg">↓</span>
                      <span className="h-px flex-1 bg-current/20" />
                    </div>

                    <div
                      className="bg-surface rounded-xl p-4"
                      style={{ boxShadow: "0 8px 18px rgba(0, 0, 0, 0.06)" }}
                    >
                      <div
                        className="text-foreground"
                        style={{
                          font: "700 clamp(1.12rem, 2.2vw, 1.32rem)/1.02 'Merriweather Sans', sans-serif",
                        }}
                      >
                        2. Policies play matches with each other.
                      </div>
                      <p className="text-foreground-muted m-0 mt-2 text-sm">
                        Policies are tested with different teammate combinations
                        and opponents.
                      </p>
                    </div>

                    <div className="text-foreground-muted flex items-center justify-center gap-2 py-0 text-sm font-medium">
                      <span className="h-px flex-1 bg-current/20" />
                      <span className="text-lg">↓</span>
                      <span className="h-px flex-1 bg-current/20" />
                    </div>

                    <div
                      className="bg-surface rounded-xl p-4"
                      style={{ boxShadow: "0 8px 18px rgba(0, 0, 0, 0.06)" }}
                    >
                      <div
                        className="text-foreground"
                        style={{
                          font: "700 clamp(1.12rem, 2.2vw, 1.32rem)/1.02 'Merriweather Sans', sans-serif",
                        }}
                      >
                        3. Policies are ranked by team performance.
                      </div>
                      <p className="text-foreground-muted m-0 mt-2 text-sm">
                        Policies are ranked by how much they improve their team
                        performance compared to the average policy (Value over
                        Replacement).
                      </p>
                    </div>
                  </div>
                </section>
              </InkSection>
            </div>

            <aside className="md:sticky md:top-5">
              <InkSection numeral="III." title="Recent Events">
                {currentSeason ? (
                  <section className="p-0">
                    <div className="space-y-3">
                      {recentEvents.map((event) => (
                        <Link
                          key={event.id}
                          href={event.href}
                          className={`${homeCardClassName} block px-4 py-2.5 no-underline transition-transform duration-150 hover:-translate-y-px`}
                          style={homeCardShadowStyle}
                        >
                          <div className="flex min-w-0 gap-3">
                            <div
                              className={
                                event.type === "entry"
                                  ? "mt-1 size-2 shrink-0 rounded-full bg-[#CF675A] shadow-[0_1px_4px_rgba(207,103,90,0.35)]"
                                  : "mt-1 size-2 shrink-0 rounded-full bg-[#308E63] shadow-[0_1px_4px_rgba(48,142,99,0.35)]"
                              }
                            />
                            <div className="min-w-0 flex-1">
                              <div className="mb-0.5 flex items-baseline justify-between gap-3">
                                <div className="text-foreground-muted text-[11px] font-medium tracking-[0.12em] uppercase">
                                  {event.type === "entry"
                                    ? "New Policy"
                                    : "Recent Match"}
                                </div>
                                <div className="text-foreground-muted shrink-0 text-[11px] tracking-[0.04em] uppercase">
                                  {formatRelativeTime(event.timestamp)}
                                </div>
                              </div>
                              {event.content}
                            </div>
                          </div>
                        </Link>
                      ))}
                    </div>
                  </section>
                ) : (
                  <section
                    className={`${homeCardClassName} border-border border p-5`}
                  >
                    <p className="text-foreground-muted text-sm">
                      Recent season activity will show up here once a public
                      season is available.
                    </p>
                  </section>
                )}
              </InkSection>
            </aside>
          </div>
        </div>
      </div>
    </StandardPageLayout>
  );
}

export const metadata: Metadata = {
  title: "Home | Softmax Dashboard",
};
