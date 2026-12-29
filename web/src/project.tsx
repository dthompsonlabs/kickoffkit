import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useOutletContext } from "react-router";
import type { Moved, Project } from "./api";
import { api } from "./api";

export const useProject = () => useOutletContext<Project>();

/** Sends one change, naming the version of the plan it was made from. If another window was faster, the page reloads the plan. */
export function useChange(data: Project, done?: (moved: Moved) => void) {
  const client = useQueryClient();
  const { id, revision } = data.project;
  return useMutation({
    mutationFn: ({ path, body = {}, method }: { path: string; body?: object; method?: string }) => api.change(id, path, { revision, ...body }, method),
    onSuccess: (moved) => done?.(moved),
    onSettled: () => client.invalidateQueries(),
  });
}

const formatter = new Intl.DateTimeFormat("en-US", { month: "short", day: "numeric", timeZone: "UTC" });
const full = new Intl.DateTimeFormat("en-US", { month: "short", day: "numeric", year: "numeric", timeZone: "UTC" });
export const day = (value: string) => (value ? formatter.format(new Date(`${value}T00:00:00Z`)) : "");
export const dayAndYear = (value: string) => (value ? full.format(new Date(`${value}T00:00:00Z`)) : "");
