"use client";

import { SubmissionWizard } from "./components/SubmissionWizard";
import { useV2Explorer } from "./V2ExplorerContext";

export function SubmitTab() {
  const { data, refreshData } = useV2Explorer();
  return (
    <SubmissionWizard
      leagues={data.leagues}
      onSubmitted={() => void refreshData()}
    />
  );
}
