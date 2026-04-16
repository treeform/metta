import { SoftmaxGuard } from "@observatory/components/SoftmaxGuard";

import { V2Explorer } from "./V2Explorer";

export default function ObservatoryV2Page() {
  return (
    <SoftmaxGuard>
      <V2Explorer />
    </SoftmaxGuard>
  );
}
