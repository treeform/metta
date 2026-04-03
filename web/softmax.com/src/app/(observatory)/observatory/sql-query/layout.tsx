import type { Metadata } from "next";
import { PropsWithChildren } from "react";

export const metadata: Metadata = {
  title: "SQL Query | Softmax Dashboard",
};

export default function Layout({ children }: PropsWithChildren) {
  return children;
}
