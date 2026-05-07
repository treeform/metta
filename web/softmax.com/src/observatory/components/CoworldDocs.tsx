"use client";

import { FC } from "react";
import Markdown from "react-markdown";
import remarkGfm from "remark-gfm";

export const CoworldDocs: FC<{ content: string; title?: string }> = ({
  content,
  title,
}) => {
  return (
    <div className="prose prose-sm dark:prose-invert max-w-none">
      {title && (
        <h2 className="text-foreground text-lg font-semibold">{title}</h2>
      )}
      <Markdown
        remarkPlugins={[remarkGfm]}
        components={{
          a: ({ href, children }) => (
            <a
              href={href}
              target="_blank"
              rel="noopener noreferrer"
              className="text-primary hover:underline"
            >
              {children}
            </a>
          ),
          img: ({ src, alt }) => (
            <img src={src} alt={alt ?? ""} className="max-w-full rounded" />
          ),
        }}
      >
        {content}
      </Markdown>
    </div>
  );
};
