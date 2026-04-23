// Adapted from gridworks Dropdown component
// (TODO: reuse through web/common package later)
"use client";

import {
  flip,
  FloatingPortal,
  offset,
  shift,
  size,
  useClick,
  useDismiss,
  useFloating,
  useInteractions,
} from "@floating-ui/react";
import { FC, PropsWithChildren, ReactNode, useCallback, useState } from "react";

export const Dropdown: FC<
  PropsWithChildren<{
    render(options: { close(): void }): ReactNode;
    contentClassName?: string;
  }>
> = ({ render, children, contentClassName }) => {
  const [isOpen, setIsOpen] = useState(false);

  const { refs, floatingStyles, context } = useFloating({
    open: isOpen,
    onOpenChange: setIsOpen,
    placement: "bottom-start",
    middleware: [
      offset(4),
      flip(),
      shift({ padding: 8 }),
      size({
        padding: 8,
        apply({ availableWidth, elements }) {
          Object.assign(elements.floating.style, {
            maxWidth: `${availableWidth}px`,
          });
        },
      }),
    ],
  });

  const click = useClick(context);
  const dismiss = useDismiss(context);
  const { getReferenceProps, getFloatingProps } = useInteractions([
    click,
    dismiss,
  ]);

  const close = useCallback(() => setIsOpen(false), []);

  return (
    <>
      <div ref={refs.setReference} {...getReferenceProps()}>
        {children}
      </div>
      {isOpen && (
        <FloatingPortal>
          <div
            ref={refs.setFloating}
            className={[
              "border-border bg-surface z-50 rounded-xl border shadow-lg",
              contentClassName,
            ]
              .filter(Boolean)
              .join(" ")}
            style={floatingStyles}
            {...getFloatingProps()}
          >
            {render({ close })}
          </div>
        </FloatingPortal>
      )}
    </>
  );
};

export const DropdownMenu: FC<PropsWithChildren> = ({ children }) => {
  return <div className="py-1">{children}</div>;
};

export const DropdownMenuItem: FC<{ title: string; onClick: () => void }> = ({
  title,
  onClick,
}) => {
  return (
    <div
      onClick={onClick}
      className="text-foreground-subtle hover:text-foreground hover:bg-surface-alt cursor-pointer px-3 py-1.5 text-sm transition-colors"
    >
      {title}
    </div>
  );
};
