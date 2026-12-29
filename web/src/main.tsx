import "@fontsource-variable/ibm-plex-sans/wght.css";
import "@fontsource/atkinson-hyperlegible/400.css";
import "@fontsource/atkinson-hyperlegible/700.css";
import "@fontsource/ibm-plex-mono/400.css";
import "./base.css";
import "./app.css";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Route, Routes } from "react-router";
import { Shell } from "./Shell";
import { DisplaySettings } from "./pages/DisplaySettings";
import { Meetings } from "./pages/Meetings";
import { NewProject } from "./pages/NewProject";
import { Plan } from "./pages/Plan";
import { ProjectFrame } from "./pages/ProjectFrame";
import { Projects } from "./pages/Projects";
import { Questions } from "./pages/Questions";
import { Report } from "./pages/Report";
import { Schedule } from "./pages/Schedule";
import { Missing } from "./ui";

const client = new QueryClient({ defaultOptions: { queries: { retry: 1, refetchOnWindowFocus: false, staleTime: 2000 } } });
const root = document.getElementById("root");
if (!root) throw new Error("The page is missing its root element");

createRoot(root).render(
  <StrictMode>
    <QueryClientProvider client={client}>
      <BrowserRouter>
        <Routes>
          <Route element={<Shell />}>
            <Route index element={<Projects />} />
            <Route path="new" element={<NewProject />} />
            <Route path="projects/:id" element={<ProjectFrame />}>
              <Route index element={<Plan />} />
              <Route path="schedule" element={<Schedule />} />
              <Route path="questions" element={<Questions />} />
              <Route path="meetings" element={<Meetings />} />
              <Route path="report" element={<Report />} />
            </Route>
            <Route path="display" element={<DisplaySettings />} />
            <Route path="*" element={<Missing />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </QueryClientProvider>
  </StrictMode>,
);
