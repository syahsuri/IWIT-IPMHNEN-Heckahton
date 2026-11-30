import { Menu } from "lucide-react";

import { Button } from "@/components/ui/button";

import { ActorPicker } from "./ActorPicker";
import { ThemeToggle } from "./ThemeToggle";
import { UrlQuickCheck } from "./UrlQuickCheck";

export function TopBar({ onOpenMenu }: { onOpenMenu: () => void }) {
  return (
    <header className="sticky top-0 z-30 flex h-14 items-center gap-3 border-b bg-background/80 px-4 backdrop-blur-md supports-[backdrop-filter]:bg-background/70 sm:px-6 lg:px-8">
      <Button variant="ghost" size="icon" className="lg:hidden" onClick={onOpenMenu} aria-label="Open navigation">
        <Menu aria-hidden />
      </Button>
      <UrlQuickCheck className="min-w-0 flex-1 sm:max-w-md" />
      <div className="ml-auto flex shrink-0 items-center gap-1.5">
        <ActorPicker />
        <ThemeToggle />
      </div>
    </header>
  );
}
