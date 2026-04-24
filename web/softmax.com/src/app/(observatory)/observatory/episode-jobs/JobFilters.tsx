"use client";
import { parseAsString, useQueryState } from "nuqs";
import {
  FC,
  use,
  useEffect,
  useMemo,
  useRef,
  useState,
  useTransition,
} from "react";

import { PolicyVersionPickerModal } from "@observatory/components/PolicyVersionPickerModal";
import { Select } from "@observatory/components/Select";
import { Spinner } from "@observatory/components/Spinner";
import {
  ALL_JOB_STATUSES,
  JobStatus,
  PolicyVersionRow,
  SeasonDetail,
  SeasonSummary,
} from "@observatory/lib/repo";

import { AppContext } from "../AppContext";

type Option = { value: string; label: string };

const PolicySelect: FC<{ defaultPolicyVersionId?: string }> = ({
  defaultPolicyVersionId,
}) => {
  const { repo } = use(AppContext);
  const [isPending, startTransition] = useTransition();
  const [policyVersionId, setPolicyVersionId] = useQueryState(
    "policyVersionId",
    parseAsString.withDefault("").withOptions({
      shallow: false,
      history: "replace",
      startTransition,
    }),
  );

  const effectiveId = policyVersionId || defaultPolicyVersionId || "";
  const [selected, setSelected] = useState<PolicyVersionRow | null>(null);
  const lastResolvedId = useRef("");

  useEffect(() => {
    if (effectiveId && effectiveId !== lastResolvedId.current) {
      lastResolvedId.current = effectiveId;
      let ignore = false;
      repo
        .getPolicyVersion(effectiveId)
        .then((policyVersion) => {
          if (!ignore) {
            setSelected(policyVersion);
          }
        })
        .catch(() => {
          if (!ignore) {
            setSelected(null);
          }
        });
      return () => {
        ignore = true;
      };
    } else if (!effectiveId) {
      lastResolvedId.current = "";
      setSelected(null);
    }
  }, [effectiveId, repo]);

  return (
    <div className="flex items-center gap-2">
      <div className="w-64">
        <PolicyVersionPickerModal
          instanceId="policy-select"
          value={selected}
          mineOnly={false}
          onChange={(policyVersion) => {
            setSelected(policyVersion);
            setPolicyVersionId(policyVersion?.id ?? null);
          }}
        />
      </div>
      <span className={isPending ? "visible" : "invisible"}>
        <Spinner />
      </span>
    </div>
  );
};

const StatusSelect: FC = () => {
  const [isPending, startTransition] = useTransition();
  const [status, setStatus] = useQueryState(
    "status",
    parseAsString.withDefault("").withOptions({
      shallow: false,
      history: "replace",
      startTransition,
    }),
  );

  const options: Option[] = ALL_JOB_STATUSES.map((s) => ({
    value: s,
    label: s,
  }));
  const selected = options.find((o) => o.value === status) ?? null;

  return (
    <div className="flex items-center gap-2">
      <div className="w-40">
        <Select<Option>
          options={options}
          value={selected}
          onChange={(opt) => setStatus((opt?.value as JobStatus) ?? null)}
          placeholder="All statuses"
          isClearable
          instanceId="status-select"
        />
      </div>
      <span className={isPending ? "visible" : "invisible"}>
        <Spinner />
      </span>
    </div>
  );
};

const SeasonSelect: FC<{ seasons: SeasonSummary[] }> = ({ seasons }) => {
  const [isPending, startTransition] = useTransition();
  const [seasonId, setSeasonId] = useQueryState(
    "seasonId",
    parseAsString.withDefault("").withOptions({
      shallow: false,
      history: "replace",
      startTransition,
    }),
  );

  type SeasonOption = Option & { version: number };
  const options: SeasonOption[] = useMemo(
    () =>
      seasons.map((s) => ({ value: s.id, label: s.name, version: s.version })),
    [seasons],
  );
  const selected = options.find((o) => o.value === seasonId) ?? null;

  return (
    <div className="flex items-center gap-2">
      <div className="w-48">
        <Select<SeasonOption>
          options={options}
          value={selected}
          onChange={(opt) => setSeasonId(opt?.value ?? null)}
          formatOptionLabel={(opt) => (
            <span>
              {opt.label}{" "}
              <span className="text-foreground-muted">(v{opt.version})</span>
            </span>
          )}
          placeholder="All seasons"
          isClearable
          instanceId="season-select"
        />
      </div>
      <span className={isPending ? "visible" : "invisible"}>
        <Spinner />
      </span>
    </div>
  );
};

const PoolSelect: FC<{ selectedSeason: SeasonDetail | null }> = ({
  selectedSeason,
}) => {
  const [isPending, startTransition] = useTransition();
  const [poolId, setPoolId] = useQueryState(
    "poolId",
    parseAsString.withDefault("").withOptions({
      shallow: false,
      history: "replace",
      startTransition,
    }),
  );

  const options: Option[] = useMemo(() => {
    if (!selectedSeason) return [];
    return selectedSeason.pools.flatMap((p) =>
      p.id ? [{ value: p.id, label: p.name }] : [],
    );
  }, [selectedSeason]);

  useEffect(() => {
    if (poolId && !options.find((o) => o.value === poolId)) {
      setPoolId(null);
    }
  }, [options, poolId, setPoolId]);

  const selected = options.find((o) => o.value === poolId) ?? null;

  return (
    <div className="flex items-center gap-2">
      <div className="w-48">
        <Select<Option>
          options={options}
          value={selected}
          onChange={(opt) => setPoolId(opt?.value ?? null)}
          placeholder={selectedSeason ? "All pools" : "Select a season first"}
          isDisabled={!selectedSeason}
          isClearable
          instanceId="pool-select"
        />
      </div>
      <span className={isPending ? "visible" : "invisible"}>
        <Spinner />
      </span>
    </div>
  );
};

export const JobFilters: FC<{
  seasons: SeasonSummary[];
  selectedSeason: SeasonDetail | null;
  defaultPolicyVersionId?: string;
}> = ({ seasons, selectedSeason, defaultPolicyVersionId }) => {
  return (
    <>
      <div>
        <div className="text-foreground-muted mb-1 text-xs">Policy</div>
        <PolicySelect defaultPolicyVersionId={defaultPolicyVersionId} />
      </div>
      <div>
        <div className="text-foreground-muted mb-1 text-xs">Status</div>
        <StatusSelect />
      </div>
      <div>
        <div className="text-foreground-muted mb-1 text-xs">Season</div>
        <SeasonSelect seasons={seasons} />
      </div>
      <div>
        <div className="text-foreground-muted mb-1 text-xs">Pool</div>
        <PoolSelect selectedSeason={selectedSeason} />
      </div>
    </>
  );
};
