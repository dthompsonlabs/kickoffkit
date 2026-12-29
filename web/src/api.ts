import { call, send } from "./http";

export type Place = [number, number];
export type ItemState = "in" | "unproven" | "out";
export type TaskStatus = "todo" | "doing" | "blocked" | "done";
export interface Risk { level: "high" | "medium" | "low"; title: string; why: string }
export interface ProjectRow {
  id: string; name: string; client: string; state: "reading" | "ready" | "failed"; problem: string; example: number; promised: string; forecast: string;
  tasks: number; done: number; questions: number; risks: Risk[]; risk_count: number; version: number; changed: boolean; unproven: number;
}
export interface Item { id: string; quote: string; places: Place[]; origin: "brief" | "person" | "meeting"; state: ItemState }
export interface Requirement extends Item { text: string }
export interface Task extends Item {
  title: string; days: number; owner: string; needs: string[]; status: TaskStatus; blocked_since: string | null; start: string; finish: string; critical: boolean;
}
export interface Question { id: string; topic: string; text: string; state: "open" | "answered"; answer: string; places: Place[]; origin: "brief" | "person" }
export interface Project {
  project: {
    id: string; name: string; client: string; start: string; promised: string; holidays: string[]; revision: number; example: number; brief: string;
    breaks: number[]; place: string | null; model: string; state: "reading" | "ready" | "failed"; problem: string;
  };
  tasks: Task[]; requirements: Requirement[]; questions: Question[]; risks: Risk[]; forecast: string;
  versions: { number: number; at: string; changes: string[] }[]; changes: string[];
}
export interface Suggestion { id: string; kind: "new_task" | "done" | "blocked" | "estimate"; days: number; days_now: number; text: string; quote: string; state: "waiting" | "accepted" | "refused"; task: string; like: string }
export interface Meeting { id: string; title: string; notes: string; state: "reading" | "ready" | "failed"; problem: string; at: string; suggestions: Suggestion[] }
export interface Server { id: "lmstudio" | "ollama"; name: string; ready: boolean; chat: string[] }
export interface About { recorded: { model: string; computer: string; date: string }; examples: { index: number; name: string; client: string }[] }
export interface Moved { moved: { title: string; from: string; to: string }[]; revision: number }

export const api = {
  about: () => call<About>("/about"),
  models: () => call<Server[]>("/models"),
  projects: () => call<ProjectRow[]>("/projects"),
  project: (id: string) => call<Project>(`/projects/${encodeURIComponent(id)}`),
  meetings: (id: string) => call<Meeting[]>(`/projects/${encodeURIComponent(id)}/meetings`),
  add: (body: object) => send<{ id: string }>("/projects", body),
  example: (index: number) => send<{ id: string }>("/projects/example", { index }),
  remove: (id: string) => send(`/projects/${id}`, undefined, "DELETE"),
  readAgain: (id: string, body: object) => send(`/projects/${id}/read`, body),
  addMeeting: (id: string, body: object) => send<{ id: string }>(`/projects/${id}/meetings`, body),
  change: (id: string, path: string, body: object, method = "PUT") => send<Moved>(`/projects/${id}/${path}`, body, method),
  report: async (id: string) => {
    const response = await fetch(`/api/projects/${id}/report.md`);
    if (!response.ok) throw new Error("The report could not be made. Try again.");
    return response.text();
  },
};
