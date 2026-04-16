"use client";

import { ReactNode } from "react";

import {
  Table,
  TableBody,
  TableHeader,
  TH,
  TR,
} from "@observatory/components/Table";

import { EmptyTableRow, SectionHeader } from "../shared";

type ListPanelProps<T> = {
  title: ReactNode;
  headers: ReactNode[];
  items: readonly T[];
  getKey: (item: T) => string;
  renderCells: (item: T) => ReactNode;
  onRowClick?: (item: T) => void;
  emptyMessage: string;
};

export function ListPanel<T>({
  title,
  headers,
  items,
  getKey,
  renderCells,
  onRowClick,
  emptyMessage,
}: ListPanelProps<T>) {
  return (
    <div className="rounded-lg border border-[var(--border)] bg-[var(--surface)] p-4">
      <SectionHeader>{title}</SectionHeader>
      <Table theme="light">
        <TableHeader>
          {headers.map((header, i) => (
            <TH key={i}>{header}</TH>
          ))}
        </TableHeader>
        <TableBody>
          {items.length ? (
            items.map((item) => (
              <TR
                key={getKey(item)}
                className={
                  onRowClick
                    ? "cursor-pointer hover:bg-[var(--surface-alt)]"
                    : undefined
                }
                onClick={onRowClick ? () => onRowClick(item) : undefined}
              >
                {renderCells(item)}
              </TR>
            ))
          ) : (
            <EmptyTableRow colSpan={headers.length} message={emptyMessage} />
          )}
        </TableBody>
      </Table>
    </div>
  );
}
