import { SoftmaxGuard } from "@observatory/components/SoftmaxGuard";

import "./v2.css";
import { V2Explorer } from "./V2Explorer";

export default function ObservatoryV2Page() {
  return (
    <SoftmaxGuard>
      <V2Explorer />
    </SoftmaxGuard>
  );
}
