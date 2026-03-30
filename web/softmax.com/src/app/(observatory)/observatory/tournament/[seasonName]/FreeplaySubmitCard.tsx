"use client";

import { use } from "react";

import { AppContext } from "@observatory-app/AppContext";
import { Card } from "@observatory/components/Card";

import { SubmitForm } from "./players/SubmitForm";

export function FreeplaySubmitCard({
  seasonName,
  existingPolicyVersionIds,
}: {
  seasonName: string;
  existingPolicyVersionIds: Set<string>;
}) {
  const { isSoftmaxTeamMember } = use(AppContext);
  if (!isSoftmaxTeamMember) return null;

  return (
    <Card title="Submit Policy">
      <SubmitForm
        seasonName={seasonName}
        existingPolicyVersionIds={existingPolicyVersionIds}
      />
    </Card>
  );
}
