"use client";

import React from "react";
import { AlertCircle, Info } from "lucide-react";

type Block =
  | { type: "heading"; level: number; text: string }
  | { type: "label"; text: string }
  | { type: "divider" }
  | { type: "code"; lang: string; content: string }
  | { type: "blockquote"; text: string }
  | { type: "table"; headers: string[]; alignments: Array<"left" | "center" | "right">; rows: string[][] }
  | { type: "list"; ordered: boolean; items: string[] }
  | { type: "kv"; items: Array<{ key: string; value: string }> }
  | { type: "paragraph"; text: string };

function isTableSeparatorLine(line: string): boolean {
  const trimmed = line.trim();
  if (!trimmed.includes("|") && !trimmed.includes("-")) return false;
  const cells = splitTableRow(trimmed);
  return cells.length >= 2 && cells.every((c) => /^:?-{2,}:?$/.test(c.trim()));
}

function splitTableRow(line: string): string[] {
  let trimmed = line.trim();
  if (trimmed.startsWith("|")) trimmed = trimmed.slice(1);
  if (trimmed.endsWith("|")) trimmed = trimmed.slice(0, -1);
  return trimmed.split("|").map((c) => c.trim());
}

function parseAlignment(cell: string): "left" | "center" | "right" {
  const t = cell.trim();
  if (t.startsWith(":") && t.endsWith(":")) return "center";
  if (t.endsWith(":")) return "right";
  return "left";
}

function looksNumeric(raw: string): boolean {
  const clean = raw
    .replace(/\*\*/g, "")
    .replace(/\*/g, "")
    .replace(/`/g, "")
    .trim();
  if (!clean) return false;
  return /^[$€£¥+\-]?[\d,]+(\.\d+)?\s*(%|USD|INR|EUR|GBP|d|bps)?$/i.test(clean);
}

function looksKeyValueLine(line: string): { key: string; value: string } | null {
  const t = line.trim();
  // Matches: *Total market value:* **55,000,000.00 USD** or **Key:** value
  const m1 = t.match(/^(\*{1,2})([^*:]{2,48}):\1\s+(.+)$/);
  if (m1) return { key: m1[2].trim(), value: m1[3].trim() };
  const m2 = t.match(/^(\*{1,2})([^*:]{2,48})\1:\s+(.+)$/);
  if (m2) return { key: m2[2].trim(), value: m2[3].trim() };
  return null;
}

function parseBlocks(source: string): Block[] {
  const lines = source.replace(/\r\n/g, "\n").split("\n");
  const blocks: Block[] = [];
  let i = 0;

  while (i < lines.length) {
    const raw = lines[i];
    const trimmed = raw.trim();

    if (!trimmed) {
      i++;
      continue;
    }

    // Fenced code block
    if (trimmed.startsWith("```")) {
      const lang = trimmed.slice(3).trim();
      const buf: string[] = [];
      i++;
      while (i < lines.length && !lines[i].trim().startsWith("```")) {
        buf.push(lines[i]);
        i++;
      }
      if (i < lines.length) i++;
      blocks.push({ type: "code", lang, content: buf.join("\n") });
      continue;
    }

    // Horizontal rule
    if (/^(-{3,}|\*{3,}|_{3,})$/.test(trimmed)) {
      blocks.push({ type: "divider" });
      i++;
      continue;
    }

    // ATX Heading (#, ##, ###, ####)
    const headingMatch = trimmed.match(/^(#{1,4})\s+(.+)$/);
    if (headingMatch) {
      blocks.push({
        type: "heading",
        level: headingMatch[1].length,
        text: headingMatch[2].trim(),
      });
      i++;
      continue;
    }

    // Standalone bold label line like **Funding sources (synthetic demo data)**
    const labelMatch = trimmed.match(/^\*\*([^*]+)\*\*:?$/);
    if (labelMatch) {
      blocks.push({ type: "label", text: labelMatch[1].trim() });
      i++;
      continue;
    }

    // GFM Table
    if (
      trimmed.includes("|") &&
      i + 1 < lines.length &&
      isTableSeparatorLine(lines[i + 1])
    ) {
      const headers = splitTableRow(trimmed);
      const alignments = splitTableRow(lines[i + 1]).map(parseAlignment);
      i += 2;
      const rows: string[][] = [];
      while (i < lines.length) {
        const rowLine = lines[i].trim();
        if (!rowLine || !rowLine.includes("|")) break;
        const cells = splitTableRow(rowLine);
        while (cells.length < headers.length) cells.push("");
        rows.push(cells.slice(0, headers.length));
        i++;
      }
      blocks.push({ type: "table", headers, alignments, rows });
      continue;
    }

    // Blockquote
    if (trimmed.startsWith(">")) {
      const buf: string[] = [];
      while (i < lines.length && lines[i].trim().startsWith(">")) {
        buf.push(lines[i].trim().replace(/^>\s?/, ""));
        i++;
      }
      blocks.push({ type: "blockquote", text: buf.join(" ") });
      continue;
    }

    // Unordered list
    if (/^[-*+]\s+/.test(trimmed)) {
      const items: string[] = [];
      while (i < lines.length && /^\s*[-*+]\s+/.test(lines[i])) {
        items.push(lines[i].trim().replace(/^[-*+]\s+/, ""));
        i++;
      }
      blocks.push({ type: "list", ordered: false, items });
      continue;
    }

    // Ordered list
    if (/^\d+\.\s+/.test(trimmed)) {
      const items: string[] = [];
      while (i < lines.length && /^\s*\d+\.\s+/.test(lines[i])) {
        items.push(lines[i].trim().replace(/^\d+\.\s+/, ""));
        i++;
      }
      blocks.push({ type: "list", ordered: true, items });
      continue;
    }

    // Key-value metric lines (*Total market value:* **55,000,000.00 USD**)
    const firstKv = looksKeyValueLine(trimmed);
    if (firstKv) {
      const items: Array<{ key: string; value: string }> = [firstKv];
      i++;
      while (i < lines.length) {
        const nextKv = looksKeyValueLine(lines[i]);
        if (!nextKv) break;
        items.push(nextKv);
        i++;
      }
      blocks.push({ type: "kv", items });
      continue;
    }

    // Paragraph (gather consecutive plain text lines)
    const para: string[] = [trimmed];
    i++;
    while (i < lines.length) {
      const next = lines[i].trim();
      if (
        !next ||
        next.startsWith("#") ||
        next.startsWith(">") ||
        next.startsWith("```") ||
        /^(-{3,}|\*{3,}|_{3,})$/.test(next) ||
        /^[-*+]\s+/.test(next) ||
        /^\d+\.\s+/.test(next) ||
        /^\*\*([^*]+)\*\*:?$/.test(next) ||
        looksKeyValueLine(next) !== null ||
        (next.includes("|") && i + 1 < lines.length && isTableSeparatorLine(lines[i + 1]))
      ) {
        break;
      }
      para.push(next);
      i++;
    }
    blocks.push({ type: "paragraph", text: para.join(" ") });
  }

  return blocks;
}

function renderInline(text: string, keyPrefix = ""): React.ReactNode[] {
  const nodes: React.ReactNode[] = [];
  const pattern = /(\*\*[^*]+\*\*|`[^`]+`|\*[^*\n]+\*)/g;
  let lastIndex = 0;
  let match: RegExpExecArray | null;
  let partIdx = 0;

  while ((match = pattern.exec(text)) !== null) {
    if (match.index > lastIndex) {
      nodes.push(text.slice(lastIndex, match.index));
    }
    const token = match[0];
    const k = `${keyPrefix}-${partIdx++}`;
    if (token.startsWith("**") && token.endsWith("**")) {
      nodes.push(
        <strong key={k} className="font-semibold text-[#101828]">
          {renderInline(token.slice(2, -2), k)}
        </strong>
      );
    } else if (token.startsWith("`") && token.endsWith("`")) {
      nodes.push(
        <code
          key={k}
          className="rounded border border-[#E4E7EC] bg-[#F2F4F7] px-1.5 py-0.5 font-mono text-[11px] text-[#344054]"
        >
          {token.slice(1, -1)}
        </code>
      );
    } else if (token.startsWith("*") && token.endsWith("*")) {
      nodes.push(
        <em key={k} className="italic text-[#475467]">
          {token.slice(1, -1)}
        </em>
      );
    }
    lastIndex = match.index + token.length;
  }

  if (lastIndex < text.length) {
    nodes.push(text.slice(lastIndex));
  }
  return nodes;
}

function formatJsonIfPure(text: string): string | null {
  const trimmed = text.trim();
  if (
    (trimmed.startsWith("{") && trimmed.endsWith("}")) ||
    (trimmed.startsWith("[") && trimmed.endsWith("]"))
  ) {
    try {
      const parsed = JSON.parse(trimmed);
      return JSON.stringify(parsed, null, 2);
    } catch {
      return null;
    }
  }
  return null;
}

function cleanHeaderLabel(raw: string): string {
  return raw.replace(/\*\*/g, "").replace(/\*/g, "").replace(/`/g, "").replace(/_/g, " ").trim();
}

export function StructuredOutput({ content }: { content: string }) {
  const prettyJson = formatJsonIfPure(content);
  if (prettyJson) {
    return <pre className="mf-code-block">{prettyJson}</pre>;
  }

  const blocks = parseBlocks(content);
  if (blocks.length === 0) {
    return <p className="text-xs text-[#667085]">No output returned.</p>;
  }

  return (
    <div className="space-y-4 text-xs leading-relaxed text-[#344054]">
      {blocks.map((block, idx) => {
        if (block.type === "heading") {
          if (block.level <= 2) {
            return (
              <h3
                key={idx}
                className="border-b border-[#E4E7EC] pb-1.5 pt-1 text-sm font-semibold text-[#101828]"
              >
                {renderInline(block.text, `h-${idx}`)}
              </h3>
            );
          }
          return (
            <h4
              key={idx}
              className="pt-1 text-xs font-semibold uppercase tracking-wider text-[#5B2D90]"
            >
              {renderInline(block.text, `h-${idx}`)}
            </h4>
          );
        }

        if (block.type === "label") {
          return (
            <div key={idx} className="flex items-center gap-2 pt-1">
              <span className="h-3.5 w-[3px] rounded-full bg-[#5B2D90]" />
              <h4 className="text-xs font-semibold text-[#101828]">
                {renderInline(block.text, `lbl-${idx}`)}
              </h4>
            </div>
          );
        }

        if (block.type === "divider") {
          return <hr key={idx} className="border-t border-[#E4E7EC]" />;
        }

        if (block.type === "code") {
          return (
            <div key={idx} className="overflow-hidden rounded-lg border border-[#1E293B]">
              {block.lang ? (
                <div className="border-b border-[#1E293B] bg-[#1E293B] px-3 py-1 text-[10px] font-semibold uppercase tracking-wider text-[#94A3B8]">
                  {block.lang}
                </div>
              ) : null}
              <pre className="overflow-x-auto bg-[#0F172A] p-3.5 font-mono text-xs leading-relaxed text-[#E2E8F0]">
                {block.content}
              </pre>
            </div>
          );
        }

        if (block.type === "blockquote") {
          const isWarn = /important|warning|caution|escalation|risk|blocked/i.test(block.text);
          return (
            <div
              key={idx}
              className={`flex items-start gap-2.5 rounded-lg border px-3.5 py-2.5 text-xs ${
                isWarn
                  ? "border-[#FEDF89] bg-[#FFFAEB] text-[#93370D]"
                  : "border-[#DFD3EE] bg-[#F5F1FA]/60 text-[#344054]"
              }`}
            >
              {isWarn ? (
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-[#B54708]" />
              ) : (
                <Info className="mt-0.5 h-4 w-4 shrink-0 text-[#5B2D90]" />
              )}
              <div className="min-w-0 leading-relaxed">{renderInline(block.text, `bq-${idx}`)}</div>
            </div>
          );
        }

        if (block.type === "kv") {
          return (
            <div
              key={idx}
              className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-3"
            >
              {block.items.map((item, kIdx) => (
                <div
                  key={kIdx}
                  className="rounded-lg border border-[#E4E7EC] bg-white px-3.5 py-2.5 shadow-soft"
                >
                  <p className="text-[10px] font-semibold uppercase tracking-wider text-[#667085]">
                    {item.key}
                  </p>
                  <p className="mt-1 text-sm font-semibold text-[#101828] tabular-nums">
                    {renderInline(item.value, `kv-${idx}-${kIdx}`)}
                  </p>
                </div>
              ))}
            </div>
          );
        }

        if (block.type === "table") {
          const numericCol = block.headers.map((_, colIdx) => {
            if (block.alignments[colIdx] === "right") return true;
            const nonEmpty = block.rows
              .map((r) => r[colIdx] || "")
              .filter((v) => v.trim().length > 0);
            return (
              nonEmpty.length > 0 &&
              nonEmpty.every((v) => looksNumeric(v))
            );
          });

          return (
            <div
              key={idx}
              className="overflow-x-auto rounded-lg border border-[#E4E7EC] bg-white shadow-soft"
            >
              <table className="w-full min-w-[540px] border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-[#E4E7EC] bg-[#F9FAFB]">
                    {block.headers.map((header, hIdx) => (
                      <th
                        key={hIdx}
                        className={`whitespace-nowrap px-3 py-2.5 text-[11px] font-semibold uppercase tracking-wider text-[#667085] ${
                          numericCol[hIdx] ? "text-right" : block.alignments[hIdx] === "center" ? "text-center" : "text-left"
                        }`}
                      >
                        {cleanHeaderLabel(header)}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#EAECF0]">
                  {block.rows.map((row, rIdx) => (
                    <tr
                      key={rIdx}
                      className="transition-colors hover:bg-[#F5F1FA]/40"
                    >
                      {row.map((cell, cIdx) => {
                        const rawClean = cell.replace(/\*\*/g, "").trim();
                        const isId = /^(SRC|COL|ACC|TXN|RUN|APR|ACT|STR|ORCH|TRC)-[A-Z0-9-]+$/i.test(rawClean);
                        const isBool = rawClean.toLowerCase() === "true" || rawClean.toLowerCase() === "false";
                        return (
                          <td
                            key={cIdx}
                            className={`px-3 py-2.5 align-top ${
                              numericCol[cIdx]
                                ? "whitespace-nowrap text-right font-medium text-[#101828] tabular-nums"
                                : block.alignments[cIdx] === "center"
                                ? "text-center"
                                : "text-left"
                            } ${isId ? "whitespace-nowrap font-mono text-[11px] font-semibold text-[#5B2D90]" : ""}`}
                          >
                            {isBool ? (
                              <span
                                className={`inline-flex items-center rounded-md border px-2 py-0.5 text-[10px] font-semibold ${
                                  rawClean.toLowerCase() === "true"
                                    ? "border-[#ABEFC6] bg-[#ECFDF3] text-[#067647]"
                                    : "border-[#E4E7EC] bg-[#F2F4F7] text-[#475467]"
                                }`}
                              >
                                {rawClean.toLowerCase() === "true" ? "Yes" : "No"}
                              </span>
                            ) : (
                              renderInline(cell, `td-${idx}-${rIdx}-${cIdx}`)
                            )}
                          </td>
                        );
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          );
        }

        if (block.type === "list") {
          const Tag = block.ordered ? "ol" : "ul";
          return (
            <Tag
              key={idx}
              className={`space-y-1.5 pl-5 ${
                block.ordered ? "list-decimal marker:font-semibold marker:text-[#5B2D90]" : "list-disc marker:text-[#5B2D90]"
              }`}
            >
              {block.items.map((item, iIdx) => (
                <li key={iIdx} className="leading-relaxed text-[#344054]">
                  {renderInline(item, `li-${idx}-${iIdx}`)}
                </li>
              ))}
            </Tag>
          );
        }

        return (
          <p key={idx} className="leading-relaxed text-[#344054]">
            {renderInline(block.text, `p-${idx}`)}
          </p>
        );
      })}
    </div>
  );
}
