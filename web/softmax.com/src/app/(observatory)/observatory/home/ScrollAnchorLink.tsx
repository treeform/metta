"use client";

import Link from "next/link";
import { MouseEvent, PropsWithChildren } from "react";

export function ScrollAnchorLink({
  href,
  className,
  children,
}: PropsWithChildren<{
  href: `#${string}`;
  className?: string;
}>) {
  function handleClick(event: MouseEvent<HTMLAnchorElement>) {
    const id = href.slice(1);
    const target = document.getElementById(id);
    if (!target) {
      return;
    }
    event.preventDefault();
    window.history.replaceState(null, "", href);
    target.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  return (
    <Link href={href} className={className} onClick={handleClick}>
      {children}
    </Link>
  );
}
