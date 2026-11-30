import { Radar } from "lucide-react";
import { NavLink } from "react-router";

import { NAV_GROUPS } from "@/lib/navigation";
import { cn } from "@/lib/utils";

import { BackendStatus } from "./BackendStatus";

export function Sidebar({ className }: { className?: string }) {
  return (
    <aside aria-label="Sidebar" className={cn("flex w-60 shrink-0 flex-col border-r border-sidebar-border bg-sidebar", className)}>
      <div className="flex h-14 items-center gap-2.5 px-5">
        <span className="grid size-7 place-items-center rounded-md bg-primary text-primary-foreground">
          <Radar className="size-4" aria-hidden />
        </span>
        <div className="leading-tight">
          <p className="text-sm font-semibold tracking-tight">IWIT</p>
          <p className="text-[11px] text-muted-foreground">Web Intelligence Tracker</p>
        </div>
      </div>

      <nav aria-label="Main" className="flex-1 overflow-y-auto px-3 pb-4">
        {NAV_GROUPS.map((group) => (
          <div key={group.label} className="mt-4 first:mt-2">
            <p className="px-2.5 pb-1.5 text-[11px] font-medium tracking-wide text-muted-foreground uppercase">
              {group.label}
            </p>
            <ul className="space-y-0.5">
              {group.items.map(({ to, label, icon: Icon }) => (
                <li key={to}>
                  <NavLink
                    to={to}
                    end={to === "/"}
                    className={({ isActive }) =>
                      cn(
                        "group relative flex items-center gap-2.5 rounded-md px-2.5 py-1.5 text-sm transition-colors",
                        isActive
                          ? "bg-accent font-medium text-foreground"
                          : "text-muted-foreground hover:bg-accent/60 hover:text-foreground",
                      )
                    }
                  >
                    {({ isActive }) => (
                      <>
                        {isActive && (
                          <span aria-hidden className="absolute inset-y-1.5 -left-3 w-0.5 rounded-r bg-primary" />
                        )}
                        <Icon className={cn("size-4", isActive ? "text-primary" : "")} aria-hidden />
                        {label}
                      </>
                    )}
                  </NavLink>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </nav>

      <div className="border-t border-sidebar-border px-5 py-3">
        <BackendStatus />
      </div>
    </aside>
  );
}
