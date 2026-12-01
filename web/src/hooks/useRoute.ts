import { useCallback, useEffect, useState } from "react";

export type Route = "home" | "write" | "library" | "worksheet";

const PATHS: Record<Route, string> = { home: "/", write: "/write", library: "/library", worksheet: "/worksheet" };

export function routeOf(pathname: string): Route {
  const path = pathname.replace(/\/+$/, "");
  return path === "/write" ? "write" : path === "/library" ? "library" : path === "/worksheet" ? "worksheet" : "home";
}

/** Path for a route, keeping the query string (so ?library=<id> follows you between pages). */
export function hrefOf(route: Route): string {
  return PATHS[route] + window.location.search;
}

/**
 * Four pages don't need a router library: the History API plus `popstate` for back/forward.
 * (Deployed hosts must serve index.html for every path; Vite's dev server already does.)
 */
export function useRoute() {
  const [route, setRoute] = useState<Route>(() => routeOf(window.location.pathname));

  useEffect(() => {
    const onPop = () => setRoute(routeOf(window.location.pathname));
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, []);

  const navigate = useCallback((next: Route) => {
    if (routeOf(window.location.pathname) !== next) window.history.pushState(null, "", hrefOf(next));
    setRoute(next);
    window.scrollTo({ top: 0 });
  }, []);

  return [route, navigate] as const;
}
