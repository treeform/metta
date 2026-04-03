"use client";

import { Merriweather, Merriweather_Sans } from "next/font/google";
import { PropsWithChildren, useState } from "react";

const merriweather = Merriweather({
  subsets: ["latin"],
  weight: ["300"],
});

const merriweatherSans = Merriweather_Sans({
  subsets: ["latin"],
  weight: ["700"],
});

export function InkSection({
  numeral,
  title,
  id,
  defaultOpen = true,
  children,
}: PropsWithChildren<{
  numeral: string;
  title: string;
  id?: string;
  defaultOpen?: boolean;
}>) {
  const [isOpen, setIsOpen] = useState(defaultOpen);

  return (
    <section className="space-y-4">
      <button
        id={id}
        type="button"
        aria-expanded={isOpen}
        onClick={() => setIsOpen((value) => !value)}
        className="ias-section-toggle flex w-full appearance-none items-baseline gap-3 rounded-none border-0 bg-transparent p-0 text-left shadow-none outline-none"
      >
        <span className={`${merriweather.className} ias-section-numeral`}>
          {numeral}
        </span>
        <span className="inline-flex items-baseline gap-2">
          <span className={`${merriweatherSans.className} ias-section-title`}>
            {title}
          </span>
          <span
            aria-hidden="true"
            className={`${merriweather.className} ias-section-chevron shrink-0 transition-transform duration-200`}
            style={{
              transform: isOpen ? "rotate(90deg)" : "rotate(0deg)",
            }}
          >
            ›
          </span>
        </span>
      </button>
      {isOpen ? children : null}
      <style jsx>{`
        .ias-section-toggle {
          color: var(--fg, #111);
        }

        .ias-section-numeral {
          color: var(--fg-muted, #c1c6ce);
          flex-shrink: 0;
          font-size: clamp(2.4rem, 4.2vw, 3.25rem);
          font-weight: 300;
          line-height: 0.76;
          transform: translateY(0.08em);
          transition: color 160ms ease;
        }

        .ias-section-title {
          color: var(--fg, #111);
          display: inline-block;
          font-size: clamp(1.22rem, 1.75vw, 1.45rem);
          font-weight: 700;
          line-height: 1;
          min-width: 0;
          padding-bottom: 0.05em;
          position: relative;
          transition: color 160ms ease;
        }

        .ias-section-title::after {
          background-color: currentColor;
          bottom: -0.03em;
          content: "";
          height: 0.24em;
          left: 0;
          position: absolute;
          right: 0;
          -webkit-mask: url("/Assets/ul.svg") no-repeat bottom / 100% 100%;
          mask: url("/Assets/ul.svg") no-repeat bottom / 100% 100%;
          transition:
            background-color 160ms ease,
            transform 160ms ease;
          transform-origin: bottom;
        }

        .ias-section-chevron {
          align-items: center;
          color: var(--fg, #111);
          display: inline-flex;
          font-size: 1.7rem;
          font-weight: 300;
          height: 1em;
          justify-content: center;
          line-height: 1;
          position: relative;
          top: 0.08em;
          transform-origin: center;
          transition:
            color 160ms ease,
            transform 200ms ease;
          width: 0.72em;
        }

        .ias-section-toggle:hover .ias-section-title,
        .ias-section-toggle:focus-visible .ias-section-title,
        .ias-section-toggle:hover .ias-section-chevron,
        .ias-section-toggle:focus-visible .ias-section-chevron {
          color: var(--accent, #859ebe);
        }

        .ias-section-toggle:hover .ias-section-title::after,
        .ias-section-toggle:focus-visible .ias-section-title::after {
          background-color: currentColor;
          transform: scaleY(1.05);
        }
      `}</style>
    </section>
  );
}
