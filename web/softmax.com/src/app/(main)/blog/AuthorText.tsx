import Link from "next/link";
import { ReactNode } from "react";

import { allPeople, getTeamMemberHref } from "../team/team-data";

const linkedAuthors = allPeople
  .map((person) => ({
    name: person.name,
    href: getTeamMemberHref(person.name),
  }))
  .filter(
    (person): person is { name: string; href: string } => person.href !== null,
  )
  .sort((a, b) => b.name.length - a.name.length);

export function renderAuthorText(author: string): ReactNode {
  const parts: ReactNode[] = [];
  let cursor = 0;

  while (cursor < author.length) {
    const match = linkedAuthors.find(({ name }) =>
      author.startsWith(name, cursor),
    );
    if (match) {
      parts.push(
        <Link
          key={`${match.href}-${cursor}`}
          href={match.href}
          className="ias-link ias-link-author"
          style={{ color: "inherit" }}
        >
          {match.name}
        </Link>,
      );
      cursor += match.name.length;
      continue;
    }

    let nextCursor = author.length;
    for (const { name } of linkedAuthors) {
      const index = author.indexOf(name, cursor);
      if (index !== -1 && index < nextCursor) {
        nextCursor = index;
      }
    }
    parts.push(author.slice(cursor, nextCursor));
    cursor = nextCursor;
  }

  return <>{parts}</>;
}
