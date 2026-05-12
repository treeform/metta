import type {
  DivisionPublic,
  GamePublic,
  LeaguePublic,
  LeaguePolicyMembershipPublic,
  LeagueSubmissionPublic,
  CompetitionEventPublic,
  PolicyPoolPublic,
  RoundPublic,
  V2EpisodeRequestRow,
  V2PolicyVersionRow,
  V2SchemaResponse,
} from "@observatory/lib/api";

export type TabKey =
  | "overview"
  | "relationship-map"
  | "uploads"
  | "my-worlds"
  | "my-players"
  | "games"
  | "leagues"
  | "divisions"
  | "league-policy-memberships"
  | "submissions"
  | "rounds"
  | "episode-requests"
  | "you";

export type DetailView =
  | { type: "game"; id: string }
  | { type: "league"; id: string }
  | { type: "division"; id: string }
  | { type: "round"; id: string }
  | { type: "pool"; id: string }
  | { type: "episode-request"; id: string }
  | { type: "coworld"; id: string }
  | { type: "policy-version"; id: string }
  | { type: "player"; id: string };

export type V2ExplorerData = {
  schema: V2SchemaResponse | null;
  policyVersions: V2PolicyVersionRow[];
  games: GamePublic[];
  leagues: LeaguePublic[];
  divisions: DivisionPublic[];
  submissions: LeagueSubmissionPublic[];
  leaguePolicyMemberships: LeaguePolicyMembershipPublic[];
  events: CompetitionEventPublic[];
  rounds: RoundPublic[];
  pools: PolicyPoolPublic[];
  episodeRequests: V2EpisodeRequestRow[];
};
