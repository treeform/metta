import type { Metadata } from "next";

import { config } from "@observatory/config";

import { SurfaceEmbed } from "../SurfaceEmbed";
import { SurfaceNotConfigured, SurfacePageShell } from "../SurfacePageShell";

export default function ChatpropPage() {
  if (!config.chatpropUrl) {
    return (
      <SurfaceNotConfigured
        serviceName="Chatprop"
        envVar="OBSERVATORY_CHATPROP_URL"
      />
    );
  }

  return (
    <SurfacePageShell>
      <SurfaceEmbed src={config.chatpropUrl} serviceName="Chatprop" />
    </SurfacePageShell>
  );
}

export const metadata: Metadata = {
  title: "Chatprop | Softmax Dashboard",
};
