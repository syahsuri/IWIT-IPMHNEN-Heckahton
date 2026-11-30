import { UserRound } from "lucide-react";

import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { useTeam } from "@/hooks/queries";
import { useActor } from "@/hooks/useActor";

/** Which team member is working in this browser (recorded in the activity log). */
export function ActorPicker() {
  const [actor, setActor] = useActor();
  const { data: team = [] } = useTeam();
  const members = team.filter((m) => m.active || m.name === actor);

  return (
    <Select value={actor || undefined} onValueChange={setActor} disabled={members.length === 0}>
      <SelectTrigger
        aria-label="Acting as"
        size="sm"
        className="w-auto gap-2 sm:w-[11.5rem] max-sm:[&>svg:last-child]:hidden"
        title={actor ? `Acting as ${actor}` : "Choose who is working"}
      >
        <UserRound className="size-4 text-muted-foreground" aria-hidden />
        <span className="hidden min-w-0 flex-1 text-left sm:block">
          <SelectValue placeholder={members.length ? "Who is working?" : "No team members yet"} />
        </span>
      </SelectTrigger>
      <SelectContent align="end">
        {members.map((member) => (
          <SelectItem key={member.id} value={member.name}>
            {member.name}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}
