/**
 * Team page — Ink & Switch article aesthetic
 */

import Link from "next/link";
import { S3_IMAGE_BASE } from "@/lib/constants";
import {
  board,
  founders,
  getPersonAnchorId,
  team,
  type Person,
} from "./team-data";

const FONT_URL =
  "https://fonts.googleapis.com/css2?family=Merriweather:ital,opsz,wght@0,18..144,300..900;1,18..144,300..900&family=Merriweather+Sans:ital,wght@0,300..800;1,300..800&display=swap";

export const metadata = {
  title: "Softmax — Team",
};

// ─── Icon ──────────────────────────────────────────────────────────────────

function TeamIcon() {
  return (
    // Three overlapping organic blobs — community as intersection
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2.5"
      strokeLinecap="round"
      strokeLinejoin="round"
      style={{
        width: "2.2em",
        height: "2.2em",
        flexShrink: 0,
        display: "block",
      }}
      aria-hidden="true"
    >
      <path d="M12.3 2.8C14.8 2.6 16.5 4.4 16 6.9C15.6 9.1 13.6 10.2 11.8 9.7C9.8 9.2 8.6 7.5 9.2 5.7C9.7 4.1 10.8 2.9 12.3 2.8Z" />
      <path d="M7.2 12.8C9.5 12.2 11.3 13.8 11 16.3C10.7 18.5 9 19.6 7.1 19C5.2 18.5 4.1 16.8 4.6 15C5 13.4 6 12.9 7.2 12.8Z" />
      <path d="M17.1 12.6C18.3 12.9 19.7 14.2 19.6 15.8C19.5 17.5 18.1 18.9 16.6 19.1C15 19.3 13.4 18.2 13.2 16.4C12.9 14.4 14.6 12.5 17.1 12.6Z" />
    </svg>
  );
}

// ─── Typography ────────────────────────────────────────────────────────────

const SectionH2 = ({ children }: { children: React.ReactNode }) => (
  <h2
    style={{
      font: "700 22px/30px 'Merriweather Sans', sans-serif",
      color: "#0E2758",
      margin: "2.5rem 0 1rem",
    }}
  >
    {children}
  </h2>
);

// ─── Link helpers ──────────────────────────────────────────────────────────

type IconKind = "website" | "twitter" | "linkedin" | "github" | "scholar";

function LinkIcon({ kind }: { kind: IconKind }) {
  const size = 16;
  const common = {
    width: size,
    height: size,
    viewBox: "0 0 24 24",
    fill: "currentColor",
    "aria-hidden": true,
    style: { display: "block" } as React.CSSProperties,
  };
  switch (kind) {
    case "website":
      return (
        <svg {...common} fill="none" stroke="currentColor" strokeWidth={2}>
          <circle cx="12" cy="12" r="9" />
          <path d="M3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18" />
        </svg>
      );
    case "twitter":
      return (
        <svg {...common}>
          <path d="M18.244 2.25h3.308l-7.227 8.26 8.502 11.24H16.17l-5.214-6.817L4.99 21.75H1.68l7.73-8.835L1.254 2.25H8.08l4.713 6.231 5.45-6.231zm-1.161 17.52h1.833L7.084 4.126H5.117l11.966 15.644z" />
        </svg>
      );
    case "linkedin":
      return (
        <svg {...common}>
          <path d="M19 3a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h14zM8.5 18V10h-3v8h3zM7 8.5A1.5 1.5 0 1 0 7 5.5a1.5 1.5 0 0 0 0 3zM18 18v-4.5c0-2.5-1.5-3.5-3-3.5a3 3 0 0 0-2.5 1.5V10H10v8h2.5v-4.3c0-.8.7-1.6 1.6-1.6s1.4.8 1.4 1.6V18H18z" />
        </svg>
      );
    case "github":
      return (
        <svg {...common}>
          <path d="M12 .5A11.5 11.5 0 0 0 .5 12a11.5 11.5 0 0 0 7.86 10.92c.58.1.79-.25.79-.56v-2.1c-3.2.7-3.88-1.37-3.88-1.37-.53-1.33-1.28-1.69-1.28-1.69-1.04-.71.08-.7.08-.7 1.15.08 1.76 1.18 1.76 1.18 1.03 1.76 2.7 1.25 3.36.96.1-.75.4-1.25.73-1.54-2.55-.29-5.23-1.28-5.23-5.68 0-1.26.45-2.28 1.18-3.08-.12-.29-.51-1.46.11-3.04 0 0 .96-.31 3.15 1.17a10.9 10.9 0 0 1 5.74 0c2.18-1.48 3.14-1.17 3.14-1.17.63 1.58.24 2.75.12 3.04.74.8 1.18 1.82 1.18 3.08 0 4.41-2.69 5.38-5.25 5.66.41.35.78 1.05.78 2.12v3.14c0 .31.21.67.8.56A11.5 11.5 0 0 0 23.5 12 11.5 11.5 0 0 0 12 .5z" />
        </svg>
      );
    case "scholar":
      return (
        <svg {...common}>
          <path d="M12 3 1 9l11 6 9-4.9V17h2V9L12 3zM5 13v4l7 4 7-4v-4l-7 4-7-4z" />
        </svg>
      );
  }
}

function personLinks(
  p: Person,
): { kind: IconKind; label: string; href: string }[] {
  const links: { kind: IconKind; label: string; href: string }[] = [];
  if (p.website)
    links.push({ kind: "website", label: "Website", href: p.website });
  if (p.twitter)
    links.push({ kind: "twitter", label: "Twitter", href: p.twitter });
  if (p.linkedin)
    links.push({ kind: "linkedin", label: "LinkedIn", href: p.linkedin });
  if (p.github) links.push({ kind: "github", label: "GitHub", href: p.github });
  if (p.scholar)
    links.push({ kind: "scholar", label: "Google Scholar", href: p.scholar });
  return links;
}

function PersonLinks({ person }: { person: Person }) {
  const links = personLinks(person);
  if (links.length === 0) return null;
  return (
    <div
      style={{
        display: "flex",
        flexWrap: "wrap",
        gap: "0.6rem",
        marginTop: "0.75rem",
        color: "#6b6a66",
      }}
    >
      {links.map((l) => (
        <a
          key={l.href}
          href={l.href}
          target="_blank"
          rel="noopener noreferrer"
          aria-label={`${person.name} — ${l.label}`}
          title={l.label}
          style={{
            display: "inline-flex",
            alignItems: "center",
            justifyContent: "center",
            width: 28,
            height: 28,
            borderRadius: "50%",
            color: "inherit",
            textDecoration: "none",
            transition: "color 120ms, background 120ms",
          }}
          className="ias-icon-link"
        >
          <LinkIcon kind={l.kind} />
        </a>
      ))}
    </div>
  );
}

// ─── Person cards ──────────────────────────────────────────────────────────

function initials(name: string): string {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((w) => w[0]?.toUpperCase() ?? "")
    .join("");
}

// Render `[text](url)` markdown-style inline links. Other text passes through.
function renderInline(text: string): React.ReactNode[] {
  const parts: React.ReactNode[] = [];
  const regex = /\[([^\]]+)\]\(([^)]+)\)/g;
  let lastIdx = 0;
  let match: RegExpExecArray | null;
  while ((match = regex.exec(text)) !== null) {
    if (match.index > lastIdx) {
      parts.push(text.slice(lastIdx, match.index));
    }
    parts.push(
      <a
        key={match.index}
        href={match[2]}
        target="_blank"
        rel="noopener noreferrer"
        className="ias-link"
      >
        {match[1]}
      </a>,
    );
    lastIdx = match.index + match[0].length;
  }
  if (lastIdx < text.length) {
    parts.push(text.slice(lastIdx));
  }
  return parts;
}

function Bio({ bio, fontSize }: { bio: string | string[]; fontSize: number }) {
  const lineHeight = Math.round(fontSize * 1.76);
  const baseStyle: React.CSSProperties = {
    font: `400 ${fontSize}px/${lineHeight}px 'Merriweather', serif`,
    margin: 0,
    maxWidth: "38rem",
  };
  if (Array.isArray(bio)) {
    return (
      <ul
        style={{
          ...baseStyle,
          paddingLeft: "1.1rem",
          listStyle: "disc",
        }}
      >
        {bio.map((line, i) => (
          <li key={i} style={{ marginBottom: "0.25rem" }}>
            {renderInline(line)}
          </li>
        ))}
      </ul>
    );
  }
  return <p style={baseStyle}>{renderInline(bio)}</p>;
}

function Headshot({ person, size }: { person: Person; size: number }) {
  const common: React.CSSProperties = {
    width: size,
    height: size,
    borderRadius: "50%",
    flexShrink: 0,
    objectFit: "cover",
    background: "#e8e4dc",
    border: "1px solid #e8e4dc",
  };
  if (person.headshot) {
    // eslint-disable-next-line @next/next/no-img-element
    return <img src={person.headshot} alt={person.name} style={common} />;
  }
  return (
    <div
      aria-label={person.name}
      style={{
        ...common,
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        font: "700 22px/1 'Merriweather Sans', sans-serif",
        color: "#0E2758",
      }}
    >
      {initials(person.name)}
    </div>
  );
}

// Featured card: photo + bio side-by-side (stacks on mobile via flexWrap).
function FeaturedPerson({
  person,
  size = 180,
  nameSize = 24,
  bioSize = 17,
}: {
  person: Person;
  size?: number;
  nameSize?: number;
  bioSize?: number;
}) {
  return (
    <div
      id={getPersonAnchorId(person)}
      style={{
        display: "flex",
        flexWrap: "wrap",
        alignItems: "flex-start",
        gap: "1.75rem",
        margin: "0 0 2.5rem",
        scrollMarginTop: "2rem",
      }}
    >
      <Headshot person={person} size={size} />
      <div style={{ flex: "1 1 18rem", minWidth: 0 }}>
        <div
          style={{
            font: `700 ${nameSize}px/${nameSize + 8}px 'Merriweather Sans', sans-serif`,
            color: "#0E2758",
          }}
        >
          {person.name}
        </div>
        <div
          style={{
            font: "400 14px/22px 'Merriweather Sans', sans-serif",
            color: "#6b6a66",
            marginBottom: "0.6rem",
          }}
        >
          {person.role}
        </div>
        <Bio bio={person.bio} fontSize={bioSize} />
        <PersonLinks person={person} />
      </div>
    </div>
  );
}

// Compact card for team grid.
function TeamCard({ person }: { person: Person }) {
  return (
    <div
      id={getPersonAnchorId(person)}
      style={{
        display: "flex",
        flexDirection: "column",
        alignItems: "flex-start",
        padding: "1.1rem",
        borderRadius: "10px",
        border: "1px solid #e8e4dc",
        background: "#fffaed",
        scrollMarginTop: "2rem",
      }}
    >
      <Headshot person={person} size={88} />
      <div
        style={{
          font: "700 17px/24px 'Merriweather Sans', sans-serif",
          color: "#0E2758",
          marginTop: "0.75rem",
        }}
      >
        {person.name}
      </div>
      <div
        style={{
          font: "400 13px/20px 'Merriweather Sans', sans-serif",
          color: "#6b6a66",
          marginBottom: "0.55rem",
        }}
      >
        {person.role}
      </div>
      <Bio bio={person.bio} fontSize={15} />
      <PersonLinks person={person} />
    </div>
  );
}

// ─── Page ──────────────────────────────────────────────────────────────────

export default function TeamPage() {
  return (
    <>
      <style>{`@import url('${FONT_URL}');`}</style>

      <div
        style={{
          fontFamily: "'Merriweather', serif",
          color: "black",
          background: "#fffdf4",
          minHeight: "100vh",
          width: "100%",
        }}
      >
        {/* ── HERO IMAGE ───────────────────────────────────────────────────── */}
        <div
          style={{
            position: "relative",
            width: "100%",
            height: "clamp(220px, 42vh, 500px)",
            overflow: "hidden",
          }}
        >
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img
            src={`${S3_IMAGE_BASE}/cellularity.png`}
            alt=""
            aria-hidden="true"
            style={{
              position: "absolute",
              inset: 0,
              width: "100%",
              height: "100%",
              objectFit: "cover",
            }}
          />
          <div
            style={{
              position: "absolute",
              top: 0,
              left: 0,
              right: 0,
              height: "28%",
              background:
                "linear-gradient(to bottom, #fffdf4 0%, transparent 100%)",
            }}
          />
          <div
            style={{
              position: "absolute",
              bottom: 0,
              left: 0,
              right: 0,
              height: "38%",
              background:
                "linear-gradient(to bottom, transparent 0%, rgba(255,253,244,0.6) 55%, #fffdf4 100%)",
            }}
          />
        </div>

        <div
          style={{
            maxWidth: "62rem",
            margin: "0 auto",
            paddingLeft: "2rem",
            paddingRight: "2rem",
            paddingBottom: "6rem",
          }}
        >
          {/* ── HEADER ───────────────────────────────────────────────────── */}
          <header
            style={{
              display: "flex",
              alignItems: "center",
              gap: "0.75rem",
              flexWrap: "wrap",
              marginBlock: "2rem 1.5rem",
            }}
          >
            <Link
              href="/"
              style={{
                display: "flex",
                alignItems: "center",
                gap: "0.75rem",
                textDecoration: "none",
                color: "inherit",
                flexShrink: 0,
              }}
            >
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                src="/Assets/Softmax brand mark.svg"
                alt=""
                aria-hidden="true"
                style={{ height: "42px", width: "auto" }}
              />
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                src="/Assets/softmax_wordmark.png"
                alt="Softmax"
                style={{ height: "24px", width: "auto" }}
              />
            </Link>

            <span
              style={{
                color: "#ccc",
                fontSize: "36px",
                fontWeight: 300,
                lineHeight: 1,
                userSelect: "none",
              }}
            >
              /
            </span>

            <span
              style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}
            >
              <TeamIcon />
              <span
                style={{
                  font: "700 30px/38px 'Merriweather Sans', sans-serif",
                  paddingBottom: "0.1em",
                  background:
                    "url('/Assets/ul.svg') no-repeat bottom / 100% 0.5em",
                }}
              >
                Team
              </span>
            </span>
          </header>

          {/* ── CONTENT ──────────────────────────────────────────────────── */}
          <article>
            <p
              style={{
                font: "400 17px/30px 'Merriweather', serif",
                margin: "0.5rem 0 0",
                maxWidth: "38rem",
              }}
            >
              We&apos;re a small team building the science of organic
              alignment—the claim that the kinds of agents that stay aligned
              with us are the kinds that stay aligned with each other. We come
              from backgrounds in AI safety, developmental biology,
              infrastructure, and collective intelligence research, brought
              together by{" "}
              <Link href="/mission" className="ias-link">
                our mission
              </Link>
              .
            </p>

            <SectionH2>Founders</SectionH2>
            {founders.map((p) => (
              <FeaturedPerson
                key={p.name}
                person={p}
                size={180}
                nameSize={26}
              />
            ))}

            <SectionH2>Board</SectionH2>
            <div
              style={{
                display: "grid",
                gridTemplateColumns:
                  "repeat(auto-fit, minmax(min(100%, 22rem), 1fr))",
                gap: "1.5rem 2rem",
                margin: "0 0 2.5rem",
              }}
            >
              {board.map((p) => (
                <FeaturedPerson
                  key={p.name}
                  person={p}
                  size={96}
                  nameSize={19}
                  bioSize={15}
                />
              ))}
            </div>

            <SectionH2>Team</SectionH2>
            <div
              style={{
                display: "grid",
                gridTemplateColumns:
                  "repeat(auto-fit, minmax(min(100%, 18rem), 1fr))",
                gap: "1rem",
                margin: "0 0 3rem",
              }}
            >
              {team.map((p) => (
                <TeamCard key={p.name} person={p} />
              ))}
            </div>

            {/* ── CTA ──────────────────────────────────────────────────── */}
            <div
              style={{
                borderTop: "1px solid #e8e4dc",
                paddingTop: "2.5rem",
                marginTop: "2rem",
                textAlign: "center",
              }}
            >
              <h2
                style={{
                  font: "700 26px/34px 'Merriweather Sans', sans-serif",
                  color: "#0E2758",
                  margin: "0 0 0.75rem",
                }}
              >
                Want to join us?
              </h2>
              <p
                style={{
                  font: "400 17px/30px 'Merriweather', serif",
                  margin: "0 auto 1.5rem",
                  maxWidth: "34rem",
                }}
              >
                We&apos;re hiring researchers and engineers to build the science
                of organic alignment.
              </p>
              <Link
                href="/jobs"
                style={{
                  display: "inline-block",
                  padding: "0.7rem 1.6rem",
                  borderRadius: "999px",
                  background: "#0E2758",
                  color: "#fffdf4",
                  textDecoration: "none",
                  font: "700 15px/1 'Merriweather Sans', sans-serif",
                  letterSpacing: "0.01em",
                }}
              >
                See open roles →
              </Link>
            </div>

            {/* TODO: re-enable once collaborator list is confirmed.
            <SectionH2>Research Collaborators</SectionH2>
            <p
              style={{
                font: "400 17px/30px 'Merriweather', serif",
                margin: "0 0 1rem",
                maxWidth: "38rem",
              }}
            >
              We work with researchers across disciplines to understand the
              state of the art. Some of the individuals and groups we
              collaborate with include:
            </p>
            <ul style={{ listStyle: "none", margin: 0, padding: 0 }}>
              {collaborators.map((c) => (
                <li
                  key={c.name}
                  style={{
                    borderTop: "1px solid #e8e4dc",
                    padding: "0.65rem 0",
                    font: "400 17px/26px 'Merriweather Sans', sans-serif",
                  }}
                >
                  <a
                    href={c.href}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="ias-link"
                  >
                    {c.name}
                  </a>
                </li>
              ))}
              <li style={{ borderTop: "1px solid #e8e4dc" }} />
            </ul>
            */}
          </article>
        </div>
      </div>
    </>
  );
}
