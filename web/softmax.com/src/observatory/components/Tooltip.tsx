// Copy-pasted from gridworks
"use client";
import {
  flip,
  FloatingPortal,
  offset,
  Placement,
  useFloating,
  useHover,
  useId,
  useInteractions,
  useRole,
} from "@floating-ui/react";
import clsx from "clsx";
import { FC, ReactNode, useState } from "react";

export const Tooltip: FC<{
  children: ReactNode;
  placement?: Placement;
  offsetPx?: number;
  className?: string;
  render: () => ReactNode;
}> = ({
  children,
  placement = "top-start",
  offsetPx = 6,
  className,
  render,
}) => {
  const [isOpen, setIsOpen] = useState(false);

  const { refs, floatingStyles, context } = useFloating({
    open: isOpen,
    onOpenChange: setIsOpen,
    placement,
    middleware: [offset(offsetPx), flip()],
  });

  const hover = useHover(context);
  const role = useRole(context, { role: "tooltip" });
  const id = useId();

  const { getReferenceProps, getFloatingProps } = useInteractions([
    hover,
    role,
  ]);
  return (
    <>
      <span
        ref={refs.setReference}
        {...getReferenceProps()}
        aria-describedby={isOpen ? id : undefined}
      >
        {children}
      </span>
      {isOpen && (
        <FloatingPortal>
          <div
            id={id}
            ref={refs.setFloating}
            {...getFloatingProps({
              style: floatingStyles,
              className: clsx(
                "z-50 rounded-lg border border-border-strong bg-surface px-3 py-1.5 text-sm shadow-xl text-foreground",
                className,
              ),
            })}
          >
            {render()}
          </div>
        </FloatingPortal>
      )}
    </>
  );
};
