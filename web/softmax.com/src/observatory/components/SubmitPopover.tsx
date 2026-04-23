"use client";

import { CopyCodeBlock } from "@observatory/components/CopyCodeBlock";
import { Dropdown } from "@observatory/components/Dropdown";
import { buildSubmitCommand } from "@observatory/utils/buildSubmitCommand";

export function SubmitPopover({
  policyName,
  seasonName,
}: {
  policyName: string;
  seasonName?: string;
}) {
  const command = buildSubmitCommand(policyName, seasonName);
  return (
    <Dropdown
      render={() => (
        <div className="w-[calc(100vw-3rem)] max-w-xl p-3">
          <CopyCodeBlock code={command} label="Paste into Claude Code" />
        </div>
      )}
      contentClassName="!rounded-lg"
    >
      <button
        type="button"
        className="text-foreground-muted hover:text-foreground cursor-pointer border-0 bg-transparent font-serif text-xs italic transition-colors hover:underline"
      >
        submit
      </button>
    </Dropdown>
  );
}
