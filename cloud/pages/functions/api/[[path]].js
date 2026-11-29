// Preserve the original HTTPS origin for CSRF checks and host-only login cookies.
export function onRequest({ request, env }) {
  return env.STUDY.fetch(request);
}
