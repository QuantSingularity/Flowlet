import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Hash } from "lucide-react";

import {
  CommandDialog,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
} from "@/components/ui/command";

import { v2 } from "../api";
import { useConsole } from "../useConsole";
import { useDebounced } from "../hooks";
import { NAV, QUICK_ACTIONS } from "./nav";

type Hit = { type: string; id: string; label: string };

const ROUTE: Record<string, (id: string) => string> = {
  payment: (id) => `/app/payments/${id}`,
  wallet: (id) => `/app/accounts/${id}`,
  journal_entry: (id) => `/app/ledger?entry=${id}`,
  workflow: (id) => `/app/workflows/${id}`,
  workflow_run: (id) => `/app/workflow-runs/${id}`,
  compliance_case: (id) => `/app/compliance?case=${id}`,
};

export default function CommandBar({
  open,
  onOpenChange,
}: {
  open: boolean;
  onOpenChange: (o: boolean) => void;
}) {
  const navigate = useNavigate();
  const { can } = useConsole();
  const [q, setQ] = useState("");
  const [hits, setHits] = useState<Hit[]>([]);
  const query = useDebounced(q.trim(), 200);

  useEffect(() => {
    if (query.length < 3) {
      setHits([]);
      return;
    }
    let alive = true;
    v2<{ data: Hit[] }>(`/search?q=${encodeURIComponent(query)}`)
      .then((r) => alive && setHits(r.data))
      .catch(() => alive && setHits([]));
    return () => {
      alive = false;
    };
  }, [query]);

  useEffect(() => {
    if (!open) setQ("");
  }, [open]);

  const go = (to: string) => {
    onOpenChange(false);
    navigate(to);
  };

  return (
    <CommandDialog open={open} onOpenChange={onOpenChange}>
      <CommandInput
        placeholder="Search payments, wallets, workflows by id, or jump to a page…"
        value={q}
        onValueChange={setQ}
      />
      <CommandList>
        <CommandEmpty>
          {query.length >= 3
            ? "No matches in this organization."
            : "Type at least 3 characters to search."}
        </CommandEmpty>
        {hits.length > 0 && (
          <CommandGroup heading="Records">
            {hits.map((h) => (
              <CommandItem
                key={`${h.type}:${h.id}`}
                value={`${h.id} ${h.label}`}
                onSelect={() => go(ROUTE[h.type]?.(h.id) ?? "/app")}
              >
                <Hash className="h-3.5 w-3.5 text-c-faint" />
                <span className="num text-[12px]">{h.id}</span>
                <span className="ml-2 truncate text-c-muted">{h.label}</span>
                <span className="ml-auto text-[10px] uppercase tracking-wider text-c-faint">
                  {h.type.replace("_", " ")}
                </span>
              </CommandItem>
            ))}
          </CommandGroup>
        )}
        <CommandGroup heading="Actions">
          {QUICK_ACTIONS.filter((a) => can(a.perm)).map((a) => (
            <CommandItem
              key={a.label}
              value={a.label}
              onSelect={() => go(a.to)}
            >
              <a.icon className="h-3.5 w-3.5 text-c-faint" />
              {a.label}
            </CommandItem>
          ))}
        </CommandGroup>
        <CommandGroup heading="Go to">
          {NAV.flatMap((g) => g.items)
            .filter((i) => !i.perm || can(i.perm))
            .map((i) => (
              <CommandItem
                key={i.to}
                value={`${i.label} ${i.keywords ?? ""}`}
                onSelect={() => go(i.to)}
              >
                <i.icon className="h-3.5 w-3.5 text-c-faint" />
                {i.label}
              </CommandItem>
            ))}
        </CommandGroup>
      </CommandList>
    </CommandDialog>
  );
}
